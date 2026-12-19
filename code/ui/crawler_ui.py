import json
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk
from urllib.parse import urlparse

try:
    from ..core.sitemap import SiteCrawler
    from ..core.sitemap_by_file import SitemapCrawler
except ImportError:
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from core.sitemap import SiteCrawler
    from core.sitemap_by_file import SitemapCrawler


def _build_path_tree(urls: list[str]) -> dict:
    """Build a nested dict tree from a list of URLs.
    Each node: { "_urls": [...], "children": { segment: node } }
    """
    tree: dict = {"_urls": [], "children": {}}
    for url in urls:
        parts = [p for p in urlparse(url).path.strip("/").split("/") if p]
        node = tree
        node["_urls"].append(url)
        for part in parts:
            node["children"].setdefault(part, {"_urls": [], "children": {}})
            node = node["children"][part]
            node["_urls"].append(url)
    return tree


class UrlTable(ttk.Frame):
    """Sortable table of URLs. Single-click opens the URL in the browser."""

    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        cols = ("#", "url")
        self._tv = ttk.Treeview(self, columns=cols, show="headings", selectmode="browse")
        self._tv.heading("#",   text="#",   anchor="center")
        self._tv.heading("url", text="URL", anchor="w")
        self._tv.column("#",   width=55,  anchor="center", stretch=False)
        self._tv.column("url", stretch=True, anchor="w",  minwidth=300)

        vsb = ttk.Scrollbar(self, orient="vertical",  command=self._tv.yview)
        hsb = ttk.Scrollbar(self, orient="horizontal", command=self._tv.xview)
        self._tv.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self._tv.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        self._tv.tag_configure("odd",  background="#f5f5f5")
        self._tv.tag_configure("even", background="#ffffff")
        self._tv.tag_configure("link", foreground="#1a6bbf")

        self._tv.bind("<ButtonRelease-1>", self._on_click)

    def load(self, urls: list[str]) -> None:
        self.clear()
        for i, url in enumerate(urls):
            tag = "odd" if i % 2 else "even"
            self._tv.insert("", tk.END, values=(i + 1, url), tags=(tag, "link"))

    def clear(self) -> None:
        for row in self._tv.get_children():
            self._tv.delete(row)

    def _on_click(self, _event) -> None:
        sel = self._tv.selection()
        if sel:
            url = self._tv.item(sel[0], "values")[1]
            webbrowser.open(url)


class FolderTable(ttk.Frame):
    """Drillable folder table. Folder rows navigate deeper; leaf rows open the URL in the browser."""

    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self._tree_data: dict = {}
        self._path: list[str] = []

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # --- nav bar ---
        nav = ttk.Frame(self)
        nav.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        nav.columnconfigure(1, weight=1)

        self._back_btn = ttk.Button(nav, text="← Back", command=self._go_back, state="disabled")
        self._back_btn.grid(row=0, column=0, sticky="w")

        self._breadcrumb = ttk.Label(nav, text="/", foreground="#555", font=("Segoe UI", 9))
        self._breadcrumb.grid(row=0, column=1, sticky="w", padx=10)

        # --- table ---
        cols = ("name", "count", "pct")
        self._tv = ttk.Treeview(self, columns=cols, show="headings", selectmode="browse")
        self._tv.heading("name",  text="Folder / URL", anchor="w")
        self._tv.heading("count", text="URLs",          anchor="center")
        self._tv.heading("pct",   text="% of level",    anchor="center")
        self._tv.column("name",  stretch=True, anchor="w",      minwidth=200)
        self._tv.column("count", width=80,     anchor="center",  stretch=False)
        self._tv.column("pct",   width=110,    anchor="center",  stretch=False)

        vsb = ttk.Scrollbar(self, orient="vertical",  command=self._tv.yview)
        hsb = ttk.Scrollbar(self, orient="horizontal", command=self._tv.xview)
        self._tv.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self._tv.grid(row=1, column=0, sticky="nsew")
        vsb.grid(row=1, column=1, sticky="ns")
        hsb.grid(row=2, column=0, sticky="ew")

        self._tv.tag_configure("odd",       background="#f5f5f5")
        self._tv.tag_configure("even",      background="#ffffff")
        self._tv.tag_configure("drillable", foreground="#1a6bbf", font=("Consolas", 10, "underline"))
        self._tv.tag_configure("leaf_url",  foreground="#2a7a2a", font=("Consolas", 10, "underline"))
        self._tv.tag_configure("leaf_dir",  foreground="#444")

        self._tv.bind("<ButtonRelease-1>", self._on_click)

    def load(self, urls: list[str]) -> None:
        self._tree_data = _build_path_tree(urls)
        self._path = []
        self._render()

    def clear(self) -> None:
        self._tree_data = {}
        self._path = []
        for row in self._tv.get_children():
            self._tv.delete(row)
        self._breadcrumb.config(text="/")
        self._back_btn.config(state="disabled")

    def _current_node(self) -> dict:
        node = self._tree_data
        for seg in self._path:
            node = node["children"][seg]
        return node

    def _render(self) -> None:
        for row in self._tv.get_children():
            self._tv.delete(row)

        node        = self._current_node()
        level_total = len(node["_urls"]) or 1

        folders = sorted(
            [(seg, info) for seg, info in node["children"].items()],
            key=lambda x: len(x[1]["_urls"]), reverse=True
        )
        leaf_urls = [
            u for u in node["_urls"]
            if not any(node["children"] and urlparse(u).path.strip("/").split("/")[len(self._path):len(self._path)+1] == [seg]
                       for seg in node["children"])
            and len([p for p in urlparse(u).path.strip("/").split("/") if p]) == len(self._path)
        ]

        i = 0
        for seg, info in folders:
            count = len(info["_urls"])
            pct   = round(count / level_total * 100, 1)
            has_children = bool(info["children"])
            label    = f"📁 {seg}"
            tag_color = "odd" if i % 2 else "even"
            tag_type  = "drillable" if has_children else "leaf_dir"
            self._tv.insert("", tk.END, iid=f"dir::{seg}",
                            values=(label, f"{count:,}", f"{pct}%"),
                            tags=(tag_color, tag_type))
            i += 1

        for url in sorted(leaf_urls):
            pct   = round(1 / level_total * 100, 1)
            label = f"🔗 {url}"
            tag_color = "odd" if i % 2 else "even"
            self._tv.insert("", tk.END, iid=f"url::{url}",
                            values=(label, "1", f"{pct}%"),
                            tags=(tag_color, "leaf_url"))
            i += 1

        crumb = "/" + "/".join(self._path)
        self._breadcrumb.config(text=crumb)
        self._back_btn.config(state="normal" if self._path else "disabled")

    def _on_click(self, _event) -> None:
        sel = self._tv.selection()
        if not sel:
            return
        iid = sel[0]
        if iid.startswith("dir::"):
            seg  = iid[5:]
            node = self._current_node()
            child = node["children"].get(seg, {})
            if child.get("children"):
                self._path.append(seg)
                self._render()
            else:
                for url in child.get("_urls", []):
                    webbrowser.open(url)
        elif iid.startswith("url::"):
            webbrowser.open(iid[5:])

    def _go_back(self) -> None:
        if self._path:
            self._path.pop()
            self._render()


class CrawlerUI:

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Site Crawler")
        self.root.geometry("800x600")
        self.root.minsize(540, 440)
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(2, weight=1)
        self._setup_widgets()

    def _setup_widgets(self):
        # --- Action radio buttons (Crawl / Load) ---
        action_frame = ttk.Frame(self.root, padding="15 15 15 0")
        action_frame.grid(row=0, column=0, sticky="ew")

        self.action_var = tk.StringVar(value="crawl")
        ttk.Radiobutton(
            action_frame, text="Crawl", variable=self.action_var,
            value="crawl", command=self._on_action_change
        ).grid(row=0, column=0, sticky="w", padx=(0, 20))
        ttk.Radiobutton(
            action_frame, text="Load from file", variable=self.action_var,
            value="load", command=self._on_action_change
        ).grid(row=0, column=1, sticky="w")

        # --- Input frame ---
        input_frame = ttk.Frame(self.root, padding="15 5 15 5")
        input_frame.grid(row=1, column=0, sticky="ew")
        input_frame.columnconfigure(1, weight=1)

        # Crawl widgets
        self.url_label = ttk.Label(input_frame, text="Target URL (required):")
        self.url_label.grid(row=0, column=0, sticky="w", padx=(0, 10), pady=5)
        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(input_frame, textvariable=self.url_var)
        self.url_entry.grid(row=0, column=1, sticky="ew", pady=5)

        self.outfile_label = ttk.Label(input_frame, text="Output filename (optional):")
        self.outfile_label.grid(row=1, column=0, sticky="w", padx=(0, 10), pady=5)
        self.file_var = tk.StringVar()
        self.outfile_entry = ttk.Entry(input_frame, textvariable=self.file_var)
        self.outfile_entry.grid(row=1, column=1, sticky="ew", pady=5)

        # Crawl mode radio buttons
        self.mode_frame = ttk.LabelFrame(input_frame, text="Crawl Mode", padding="8 4")
        self.mode_frame.grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 2))

        self.mode_var = tk.StringVar(value="by_file")
        ttk.Radiobutton(
            self.mode_frame, text="By File  (sitemap.xml)", variable=self.mode_var, value="by_file"
        ).grid(row=0, column=0, sticky="w", padx=(0, 20))
        ttk.Radiobutton(
            self.mode_frame, text="Follow Links", variable=self.mode_var, value="default"
        ).grid(row=0, column=1, sticky="w")

        # Load widgets (initially hidden)
        self.load_label = ttk.Label(input_frame, text="Select file:")
        self.load_combo_var = tk.StringVar()
        self.load_combo = ttk.Combobox(
            input_frame, textvariable=self.load_combo_var,
            state="readonly", width=40
        )

        # --- Controls ---
        control_frame = ttk.Frame(self.root, padding="15 5 15 5")
        control_frame.grid(row=2, column=0, sticky="ew")
        control_frame.columnconfigure(2, weight=1)

        self.start_btn = ttk.Button(
            control_frame, text="Start Crawl", command=self.start_crawl
        )
        self.start_btn.grid(row=0, column=0, sticky="w")

        self.status_label = ttk.Label(control_frame, text="Ready", foreground="gray")
        self.status_label.grid(row=0, column=1, sticky="w", padx=15)

        self.count_label = ttk.Label(
            control_frame, text="Total: —", font=("Segoe UI", 10, "bold"), foreground="gray"
        )
        self.count_label.grid(row=0, column=2, sticky="e", padx=(0, 5))

        # --- Tabs ---
        tab_frame = ttk.Frame(self.root, padding="15 5 15 15")
        tab_frame.grid(row=3, column=0, sticky="nsew")
        tab_frame.columnconfigure(0, weight=1)
        tab_frame.rowconfigure(0, weight=1)

        self.notebook = ttk.Notebook(tab_frame)
        self.notebook.grid(row=0, column=0, sticky="nsew")

        self.url_table = UrlTable(self.notebook, padding="4")
        self.notebook.add(self.url_table, text="All URLs")

        self.folder_table = FolderTable(self.notebook, padding="8")
        self.notebook.add(self.folder_table, text="Folders")

        self.root.rowconfigure(3, weight=1)
        self.root.rowconfigure(2, weight=0)
        self.root.rowconfigure(1, weight=0)
        self.root.rowconfigure(0, weight=0)

    def _on_action_change(self):
        if self.action_var.get() == "crawl":
            # show crawl widgets
            self.url_label.grid()
            self.url_entry.grid()
            self.outfile_label.grid()
            self.outfile_entry.grid()
            self.mode_frame.grid()
            # hide load widgets
            self.load_label.grid_remove()
            self.load_combo.grid_remove()
            self.start_btn.config(text="Start Crawl")
        else:
            # hide crawl widgets
            self.url_label.grid_remove()
            self.url_entry.grid_remove()
            self.outfile_label.grid_remove()
            self.outfile_entry.grid_remove()
            self.mode_frame.grid_remove()
            # show load widgets
            self.load_label.grid(row=0, column=0, sticky="w", padx=(0, 10), pady=5)
            self.load_combo.grid(row=0, column=1, sticky="ew", pady=5)
            self._refresh_out_files()
            self.start_btn.config(text="Load File")

    def _refresh_out_files(self):
        out_dir = Path(__file__).parent.parent.parent / "out"
        if not out_dir.exists():
            out_dir = Path("out")
        files = sorted(p.name for p in out_dir.glob("*.json")) if out_dir.exists() else []
        self.load_combo["values"] = files
        if files and not self.load_combo_var.get():
            self.load_combo_var.set(files[0])

    def start_crawl(self):
        if self.action_var.get() == "load":
            self._load_file()
            return

        url = self.url_var.get().strip()
        output_file = self.file_var.get().strip() or None

        if not url:
            messagebox.showerror("Input Error", "Target URL is required.")
            self.url_entry.focus()
            return

        if not url.startswith(("http://", "https://")):
            url = "https://" + url
            self.url_var.set(url)

        if output_file and not output_file.endswith(".json"):
            output_file += ".json"

        self.start_btn.config(state="disabled")
        self.status_label.config(text="Crawling, please wait...", foreground="blue")
        self.count_label.config(text="Total: …", foreground="gray")
        self._clear_results()

        threading.Thread(
            target=self._run_crawler, args=(url, output_file), daemon=True
        ).start()

    def _load_file(self):
        filename = self.load_combo_var.get().strip()
        if not filename:
            messagebox.showerror("Input Error", "Please select a file.")
            return

        out_dir = Path(__file__).parent.parent.parent / "out"
        if not out_dir.exists():
            out_dir = Path("out")
        path = out_dir / filename

        try:
            with open(path, encoding="utf-8") as f:
                results = json.load(f)
        except Exception as e:
            messagebox.showerror("Error", f"Could not load file:\n{e}")
            return

        self.status_label.config(text=f"Loaded: {filename}", foreground="green")
        self.count_label.config(text=f"Total: {len(results):,} URLs", foreground="green")
        self._clear_results()
        self.url_table.load(results)
        self.folder_table.load(results)

    def _run_crawler(self, url: str, output_file: str | None):
        try:
            if self.mode_var.get() == "by_file":
                crawler = SitemapCrawler(target_url=url, output_file=output_file)
            else:
                crawler = SiteCrawler(target_url=url, output_file=output_file)
            results = crawler.run()
            self.root.after(0, self._on_complete, results, None)
        except Exception as e:
            self.root.after(0, self._on_complete, None, str(e))

    def _on_complete(self, results: list[str] | None, error: str | None):
        self.start_btn.config(state="normal")

        if error:
            self.status_label.config(text="Crawl failed", foreground="red")
            self.count_label.config(text="Total: —", foreground="gray")
            messagebox.showerror("Error", f"Crawl failed:\n{error}")
            return

        self.status_label.config(text="Done", foreground="green")
        self.count_label.config(text=f"Total: {len(results):,} URLs", foreground="green")
        self.url_table.load(results)
        self.folder_table.load(results)

    def _clear_results(self):
        self.url_table.clear()
        self.folder_table.clear()


if __name__ == "__main__":
    root = tk.Tk()
    CrawlerUI(root)
    root.mainloop()
