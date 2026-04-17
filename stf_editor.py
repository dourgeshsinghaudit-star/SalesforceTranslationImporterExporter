import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import csv
import re
import ctypes
import os
import shutil

# Fix for blurry text on High DPI Windows screens
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

# --- Custom Class for Hover Tooltips ---
class ToolTip(object):
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tooltip_window = None
        self.widget.bind("<Enter>", self.enter)
        self.widget.bind("<Leave>", self.leave)

    def enter(self, event=None):
        x, y, cx, cy = self.widget.bbox("insert")
        x += self.widget.winfo_rootx() + 25
        y += self.widget.winfo_rooty() + 25
        self.tooltip_window = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        label = tk.Label(tw, text=self.text, justify=tk.LEFT,
                         background="#ffffe0", foreground="#000000", relief=tk.SOLID, borderwidth=1,
                         font=("Segoe UI", 9, "normal"), padx=3, pady=2)
        label.pack(ipadx=1)

    def leave(self, event=None):
        if self.tooltip_window:
            self.tooltip_window.destroy()
            self.tooltip_window = None

# --- Main Application ---
class STFEditorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Salesforce STF Expert Editor - Ultimate Version")
        self.root.geometry("1300x850")
        
        # State Variables
        self.current_file = None
        self.headers = []
        self.file_metadata = [] 
        self.all_data = {}
        self.next_id = 0
        self.modified_records = set()
        self.flagged_records = set() 
        self.detected_lang = "None"
        self.column_vars = {}
        self.widgets = {} 
        self.dark_mode = False 
        self.show_modified = False # Tracks if the "Show Modified" filter is active

        self.lang_map = {
            'fr': 'French', 'es': 'Spanish', 'de': 'German', 'it': 'Italian',
            'ja': 'Japanese', 'pt_BR': 'Portuguese (Brazil)', 'zh_CN': 'Chinese (Simplified)'
        }
        
        self.setup_ui()
        self.apply_theme() 
        self.setup_shortcuts()

    def setup_shortcuts(self):
        self.root.bind("<Control-s>", lambda e: self.save_file())
        self.root.bind("<Control-e>", lambda e: self.export_for_salesforce())

    def setup_ui(self):
        btn_font = ("Segoe UI", 9, "bold")
        
        # --- Top Menu Toolbar ---
        self.top_frame = tk.Frame(self.root, pady=10, padx=15)
        self.top_frame.pack(fill=tk.X)

        btn_open = tk.Button(self.top_frame, text="📁 Open", command=self.open_file, font=btn_font, relief=tk.FLAT, bg="#e0e0e0", cursor="hand2", padx=10, pady=5)
        btn_open.pack(side=tk.LEFT, padx=5)
        ToolTip(btn_open, "Open an STF file to begin translating.")

        btn_save = tk.Button(self.top_frame, text="💾 Save Draft", command=self.save_file, font=btn_font, relief=tk.FLAT, bg="#e0e0e0", cursor="hand2", padx=10, pady=5)
        btn_save.pack(side=tk.LEFT, padx=5)
        ToolTip(btn_save, "Save your current progress so you can resume later. (Ctrl+S)\nThis saves the file exactly as it is.")
        
        btn_merge = tk.Button(self.top_frame, text="🔀 Compare & Merge", command=self.compare_and_merge, font=btn_font, relief=tk.FLAT, bg="#9C27B0", fg="white", cursor="hand2", padx=10, pady=5)
        btn_merge.pack(side=tk.LEFT, padx=5)
        ToolTip(btn_merge, "Select another STF file and merge its translations into this one.\nConflicts will be flagged automatically.")
        
        btn_export = tk.Button(self.top_frame, text="🚀 Export for Salesforce", command=self.export_for_salesforce, font=btn_font, relief=tk.FLAT, bg="#4CAF50", fg="white", cursor="hand2", padx=10, pady=5)
        btn_export.pack(side=tk.LEFT, padx=5)
        ToolTip(btn_export, "Export a perfectly clean file ready to be imported back into Salesforce. (Ctrl+E)\nStrips out untranslated records to prevent data wiping.")
        
        btn_rollback = tk.Button(self.top_frame, text="↩️ Rollback", command=self.restore_backup, font=btn_font, relief=tk.FLAT, bg="#ff9800", fg="white", cursor="hand2", padx=10, pady=5)
        btn_rollback.pack(side=tk.LEFT, padx=5)
        ToolTip(btn_rollback, "Discard unsaved changes and restore the file to its last saved state.")

        btn_theme = tk.Button(self.top_frame, text="🌓 Toggle Theme", command=self.toggle_theme, font=btn_font, relief=tk.FLAT, bg="#444444", fg="white", cursor="hand2", padx=10, pady=5)
        btn_theme.pack(side=tk.RIGHT, padx=5)
        ToolTip(btn_theme, "Switch between Light and Dark mode.")

        self.lang_label = tk.Label(self.top_frame, text="Lang: None", font=("Segoe UI", 10, "bold"), fg="#2196F3")
        self.lang_label.pack(side=tk.RIGHT, padx=10)

        # --- Filter Bar ---
        self.filter_frame = tk.Frame(self.root, padx=15, pady=5)
        self.filter_frame.pack(fill=tk.X)

        tk.Label(self.filter_frame, text="Type:", font=("Segoe UI", 9)).pack(side=tk.LEFT)
        self.metadata_type_var = tk.StringVar(value="All")
        self.metadata_dropdown = ttk.Combobox(self.filter_frame, textvariable=self.metadata_type_var, state="readonly", width=12)
        self.metadata_dropdown.pack(side=tk.LEFT, padx=(5, 15))
        self.metadata_dropdown.bind("<<ComboboxSelected>>", lambda e: self.apply_filter())

        tk.Label(self.filter_frame, text="Status:", font=("Segoe UI", 9)).pack(side=tk.LEFT)
        self.status_var = tk.StringVar(value="All")
        ttk.Combobox(self.filter_frame, textvariable=self.status_var, values=["All", "Translated", "Untranslated", "Flagged"], state="readonly", width=12).pack(side=tk.LEFT, padx=(5, 15))
        self.status_var.trace_add("write", lambda *args: self.apply_filter())

        tk.Label(self.filter_frame, text="Search:", font=("Segoe UI", 9)).pack(side=tk.LEFT)
        self.filter_entry = ttk.Entry(self.filter_frame, width=25)
        self.filter_entry.pack(side=tk.LEFT, padx=5)
        self.filter_entry.bind("<KeyRelease>", lambda e: self.apply_filter())

        # Moved Columns Button
        self.column_menu_button = tk.Menubutton(self.filter_frame, text="⚙️ Columns", font=btn_font, relief=tk.FLAT, bg="#e0e0e0", cursor="hand2", padx=8, pady=2)
        self.column_menu_button.pack(side=tk.LEFT, padx=(15, 5))
        self.column_menu = tk.Menu(self.column_menu_button, tearoff=0)
        self.column_menu_button.config(menu=self.column_menu)
        ToolTip(self.column_menu_button, "Show or hide specific columns in the table.")

        # New "Show Modified" Button
        self.btn_show_changes = tk.Button(self.filter_frame, text="✏️ Show Modified", command=self.toggle_show_changes, font=btn_font, relief=tk.FLAT, bg="#e0e0e0", cursor="hand2", padx=8, pady=2)
        self.btn_show_changes.pack(side=tk.LEFT, padx=5)
        ToolTip(self.btn_show_changes, "Filter the table to display ONLY the records you have edited during this session.")

        # --- Table ---
        self.table_frame = tk.Frame(self.root, padx=15, pady=5)
        self.table_frame.pack(fill=tk.BOTH, expand=True)

        self.tree = ttk.Treeview(self.table_frame, show="headings", selectmode="browse")
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        sb = ttk.Scrollbar(self.table_frame, command=self.tree.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.config(yscrollcommand=sb.set)
        self.tree.bind("<<TreeviewSelect>>", self.select_record)

        # --- Editor Frame ---
        self.editor_container = tk.Frame(self.root, padx=15, pady=10)
        self.editor_container.pack(fill=tk.X)

        self.editor_frame = tk.LabelFrame(self.editor_container, text=" Translation Editor ", font=("Segoe UI", 10, "bold"), padx=15, pady=10, relief=tk.GROOVE)
        self.editor_frame.pack(fill=tk.X)

        self.entry_container = tk.Frame(self.editor_frame)
        self.entry_container.pack(fill=tk.X)

        self.val_msg = tk.Label(self.editor_frame, text="", fg="red", font=("Segoe UI", 9, "bold"))
        self.val_msg.pack(pady=5)

        # Controls
        self.ctrl_frame = tk.Frame(self.editor_frame)
        self.ctrl_frame.pack(fill=tk.X, pady=5)

        btn_update = tk.Button(self.ctrl_frame, text="✓ Update Selected", command=self.update_record, font=btn_font, relief=tk.FLAT, bg="#2196F3", fg="white", cursor="hand2", padx=15, pady=5)
        btn_update.pack(side=tk.LEFT, padx=5)
        ToolTip(btn_update, "Save the text above to the selected record and jump to the next one.\nKeyboard shortcut: Ctrl + Enter")
        
        self.flag_var = tk.BooleanVar(value=False)
        chk_flag = tk.Checkbutton(self.ctrl_frame, text="🚩 Flag for Review", variable=self.flag_var, command=self.toggle_flag, font=("Segoe UI", 9, "bold"), fg="#D84315")
        chk_flag.pack(side=tk.LEFT, padx=20)
        ToolTip(chk_flag, "Mark this translation so you can easily find it later for review.")

    # --- Show Modified Toggle Logic ---
    def toggle_show_changes(self):
        self.show_modified = not self.show_modified
        if self.show_modified:
            # Highlight button yellow when active
            self.btn_show_changes.config(bg="#FFF176", fg="black") 
        else:
            # Reset back to default
            self.btn_show_changes.config(bg="#e0e0e0", fg="black")
        self.apply_filter()

    # --- Dark Mode Logic ---
    def toggle_theme(self):
        self.dark_mode = not self.dark_mode
        self.apply_theme()

    def apply_theme(self):
        bg = "#2b2b2b" if self.dark_mode else "#f4f5f7"
        fg = "#ffffff" if self.dark_mode else "#000000"
        panel_bg = "#333333" if self.dark_mode else "#ffffff"
        input_bg = "#444444" if self.dark_mode else "#ffffff"
        
        self.root.config(bg=bg)
        
        def update_widget(widget):
            try:
                wtype = widget.winfo_class()
                if wtype in ('Frame', 'LabelFrame', 'Label'):
                    if widget != self.val_msg and widget != self.lang_label:
                        widget.config(bg=bg if wtype == 'Frame' else panel_bg, fg=fg)
                elif wtype == 'Checkbutton':
                    widget.config(bg=panel_bg, fg=fg, selectcolor=input_bg)
                elif wtype in ('Entry', 'Text'):
                    widget.config(bg=input_bg, fg=fg, insertbackground=fg)
            except Exception:
                pass
            for child in widget.winfo_children():
                update_widget(child)

        update_widget(self.root)
        self.top_frame.config(bg=bg)
        self.filter_frame.config(bg=bg)
        self.table_frame.config(bg=bg)
        self.editor_container.config(bg=bg)

        style = ttk.Style()
        style.theme_use("default")
        style.configure("Treeview", background=panel_bg, foreground=fg, fieldbackground=panel_bg, borderwidth=0)
        style.configure("Treeview.Heading", background="#444" if self.dark_mode else "#eceff1", foreground=fg, font=("Segoe UI", 9, "bold"))
        style.map('Treeview', background=[('selected', '#2196F3')])

    # --- Diff & Merge Logic ---
    def compare_and_merge(self):
        if not self.headers:
            messagebox.showwarning("Warning", "Please open your primary STF file first.")
            return

        filepath = filedialog.askopenfilename(title="Select File to Merge", filetypes=(("STF Files", "*.stf"), ("All", "*.*")))
        if not filepath: return

        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                raw_data = [l.strip('\n') for l in lines if '\t' in l]
                
                reader = csv.reader(raw_data, delimiter='\t')
                merge_headers = next(reader)
                
                t_idx_main = next((i for i, h in enumerate(self.headers) if h.lower() == "translation"), -1)
                t_idx_merge = next((i for i, h in enumerate(merge_headers) if h.lower() == "translation"), -1)

                if t_idx_main == -1 or t_idx_merge == -1:
                    messagebox.showerror("Error", "Both files must have a TRANSLATION column to merge.")
                    return

                incoming_data = {}
                for row in reader:
                    if len(row) > t_idx_merge:
                        incoming_data[row[0]] = row[t_idx_merge]

                updates = 0
                conflicts = 0
                
                for rid, row in self.all_data.items():
                    key = row[0]
                    if key in incoming_data:
                        incoming_trans = incoming_data[key].strip()
                        current_trans = row[t_idx_main].strip() if len(row) > t_idx_main else ""
                        
                        if incoming_trans and incoming_trans != current_trans:
                            if current_trans == "":
                                self.all_data[rid][t_idx_main] = incoming_trans
                                self.modified_records.add(rid)
                                updates += 1
                            else:
                                conflicts += 1
                                self.all_data[rid][t_idx_main] = incoming_trans
                                self.modified_records.add(rid)
                                self.flagged_records.add(rid) 

            self.apply_filter()
            messagebox.showinfo("Merge Complete", f"Merge finished!\n\nAuto-filled blank translations: {updates}\nConflicts found & overwritten: {conflicts}\n\nNote: All conflicts have been marked with a '🚩 Flag' so you can review them.")
            
        except Exception as e:
            messagebox.showerror("Error", f"Could not merge files:\n{e}")

    # --- Core Mechanics & Features ---
    def open_file(self):
        filepath = filedialog.askopenfilename(filetypes=(("STF Files", "*.stf"), ("All", "*.*")))
        if not filepath: return
        self.load_file(filepath)

    def load_file(self, filepath):
        self.current_file = filepath
        self.all_data.clear()
        self.file_metadata = []
        self.modified_records.clear()
        self.flagged_records.clear()
        
        # Reset the Show Modified toggle when loading a new file
        self.show_modified = False
        self.btn_show_changes.config(bg="#e0e0e0", fg="black")

        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                raw_data = []
                for l in lines:
                    if '\t' in l: raw_data.append(l.strip('\n'))
                    else: self.file_metadata.append(l)
                
                meta_str = "".join(self.file_metadata)
                match = re.search(r"(?:Language code:|# Language:)\s*(\w+)", meta_str)
                code = match.group(1) if match else "Unknown"
                self.detected_lang = self.lang_map.get(code, code)
                self.lang_label.config(text=f"Lang: {self.detected_lang}")

                reader = csv.reader(raw_data, delimiter='\t')
                self.headers = next(reader)
                self.tree["columns"] = self.headers
                
                self.column_menu.delete(0, tk.END)
                for col in self.headers:
                    self.tree.heading(col, text=col)
                    var = tk.BooleanVar(value=True)
                    self.column_vars[col] = var
                    self.column_menu.add_checkbutton(label=col, variable=var, command=self.update_cols)

                prefixes = set()
                for row in reader:
                    self.all_data[self.next_id] = row
                    if row and '.' in row[0]: prefixes.add(row[0].split('.')[0])
                    self.next_id += 1

                self.metadata_dropdown["values"] = ["All"] + sorted(list(prefixes))
                self.metadata_type_var.set("CustomLabel" if "CustomLabel" in prefixes else "All")
                self.build_inputs()
                self.apply_filter()
        except Exception as e: messagebox.showerror("Error", f"Failed to load file:\n{e}")

    def build_inputs(self):
        for w in self.entry_container.winfo_children(): w.destroy()
        self.widgets = {}
        
        for i, h in enumerate(self.headers):
            header_frame = tk.Frame(self.entry_container)
            header_frame.grid(row=0, column=i, sticky="w", padx=5)
            
            tk.Label(header_frame, text=h, font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)
            
            if h.upper() in ["LABEL", "TRANSLATION"]:
                widget = tk.Text(self.entry_container, width=42, height=6, wrap=tk.WORD, font=("Segoe UI", 10), relief=tk.SOLID, borderwidth=1)
                widget.bind("<KeyRelease>", self.run_validation)
                widget.bind("<Control-Return>", lambda e: self.update_record())
            else:
                widget = tk.Entry(self.entry_container, width=30, font=("Segoe UI", 10), relief=tk.SOLID, borderwidth=1)
                
            widget.grid(row=1, column=i, padx=5, pady=5, sticky="n")
            self.widgets[h] = widget
        self.apply_theme() 

    def get_widget_value(self, h):
        w = self.widgets[h]
        if isinstance(w, tk.Text): return w.get("1.0", tk.END).strip('\n')
        return w.get()

    def set_widget_value(self, h, val):
        w = self.widgets[h]
        if isinstance(w, tk.Text):
            w.delete("1.0", tk.END)
            w.insert("1.0", val)
        else:
            w.delete(0, tk.END)
            w.insert(0, val)

    def run_validation(self, event=None):
        trans_idx = next((i for i, h in enumerate(self.headers) if h.upper() == "TRANSLATION"), -1)
        label_idx = next((i for i, h in enumerate(self.headers) if h.upper() == "LABEL"), -1)
        if trans_idx == -1: return

        trans_text = self.get_widget_value(self.headers[trans_idx])
        label_text = self.get_widget_value(self.headers[label_idx]) if label_idx != -1 else ""
        
        errors = []
        placeholders = re.findall(r"\{\d+\}", label_text)
        for p in placeholders:
            if p not in trans_text: errors.append(f"❌ Missing placeholder: {p}")

        tags = re.findall(r"<[^>]+>", label_text)
        for t in tags:
            tag_name = t.split()[0].replace('>', '')
            if tag_name not in trans_text: errors.append(f"⚠️ HTML tag mismatch: {tag_name}")

        self.val_msg.config(text=" | ".join(errors) if errors else "✅ Validated", fg="red" if errors else "green")

    def toggle_flag(self):
        sel = self.tree.focus()
        if not sel: return
        rid = int(sel)
        if self.flag_var.get():
            self.flagged_records.add(rid)
        else:
            self.flagged_records.discard(rid)
        
        vals = list(self.all_data[rid])
        if self.flag_var.get():
            vals[0] = "🚩 " + vals[0]
        self.tree.item(sel, values=vals)

    def update_cols(self):
        self.tree["displaycolumns"] = [c for c in self.headers if self.column_vars[c].get()]

    def apply_filter(self):
        if not self.headers: return
        f_text = self.filter_entry.get().lower()
        m_type = self.metadata_type_var.get()
        status = self.status_var.get()
        
        t_idx = next((i for i, h in enumerate(self.headers) if h.lower() == "translation"), -1)
        self.tree.delete(*self.tree.get_children())
        
        for rid, row in self.all_data.items():
            # Apply Show Modified filter first
            if self.show_modified and rid not in self.modified_records: continue
            
            if m_type != "All" and not row[0].startswith(m_type + "."): continue
            if f_text and f_text not in " ".join(row).lower(): continue
            
            if status == "Flagged" and rid not in self.flagged_records: continue
            
            if t_idx != -1 and status in ["Translated", "Untranslated"]:
                has = len(row) > t_idx and row[t_idx].strip() != ""
                if (status == "Translated" and not has) or (status == "Untranslated" and has): continue
            
            display_row = list(row)
            if rid in self.flagged_records:
                display_row[0] = "🚩 " + display_row[0]
                
            self.tree.insert("", tk.END, iid=str(rid), values=display_row)

    def select_record(self, event):
        sel = self.tree.focus()
        if not sel: return
        
        rid = int(sel)
        vals = self.all_data[rid] 
        
        for i, h in enumerate(self.headers):
            if i < len(vals): self.set_widget_value(h, vals[i])
            
        self.flag_var.set(rid in self.flagged_records)
        self.run_validation()

    def update_record(self):
        sel = self.tree.focus()
        if not sel: return
        rid = int(sel)
        new_vals = [self.get_widget_value(h) for h in self.headers]
        
        self.all_data[rid] = new_vals
        self.modified_records.add(rid)
        
        display_vals = list(new_vals)
        if rid in self.flagged_records: display_vals[0] = "🚩 " + display_vals[0]
        
        self.tree.item(sel, values=display_vals)
        self.run_validation()
        
        next_item = self.tree.next(sel)
        if next_item:
            self.tree.selection_set(next_item)
            self.tree.focus(next_item)
            self.select_record(None)

    def create_backup(self, filepath):
        if os.path.exists(filepath): shutil.copy(filepath, filepath + ".bak")

    def restore_backup(self):
        if not self.current_file: return
        bak_path = self.current_file + ".bak"
        if not os.path.exists(bak_path): return messagebox.showwarning("No Backup", "No backup exists.")
        if messagebox.askyesno("Restore", "Discard unsaved changes and restore backup?"):
            shutil.copy(bak_path, self.current_file)
            self.load_file(self.current_file)
            messagebox.showinfo("Restored", "Backup restored.")

    def save_file(self):
        if not self.headers: return
        path = filedialog.asksaveasfilename(defaultextension=".stf")
        if not path: return
        try:
            self.create_backup(path) 
            with open(path, 'w', encoding='utf-8', newline='') as f:
                f.writelines(self.file_metadata)
                writer = csv.writer(f, delimiter='\t')
                writer.writerow(self.headers)
                writer.writerows(self.all_data.values())
            self.current_file = path 
            messagebox.showinfo("Success", "Draft saved! Backup created.")
        except Exception as e: messagebox.showerror("Error", f"Save failed:\n{e}")

    def export_for_salesforce(self):
        t_idx = next((i for i, h in enumerate(self.headers) if h.lower() == "translation"), -1)
        if t_idx == -1: return
        
        scope = "all"
        if self.modified_records:
            ans = messagebox.askyesnocancel("Export", f"Export only {len(self.modified_records)} modified records?")
            if ans is None: return
            if ans: scope = "mod"

        path = filedialog.asksaveasfilename(defaultextension=".stf")
        if not path: return
        
        lang_code = "fr"
        for l in self.file_metadata:
            if "Language code:" in l: lang_code = l.split(":")[1].strip()

        try:
            self.create_backup(path)
            with open(path, 'w', encoding='utf-8', newline='') as f:
                f.write(f"Language code: {lang_code}\nType: Bilingual\n\n------------------TRANSLATED-------------------\n")
                writer = csv.writer(f, delimiter='\t')
                
                exp_headers = list(self.headers)
                exp_headers[0] = "# KEY"
                writer.writerow(exp_headers)
                
                export_count = 0
                for rid, row in self.all_data.items():
                    if scope == "mod" and rid not in self.modified_records: continue
                    # Only write rows that actually have a translation
                    if len(row) > t_idx and row[t_idx].strip() != "": 
                        writer.writerow(row)
                        export_count += 1
                        
            self.current_file = path
            messagebox.showinfo("Export Complete", f"Exported {export_count} translated records successfully!\n\nReady to be imported into Salesforce.")
        except Exception as e:
            messagebox.showerror("Error", f"Could not export:\n{e}")

if __name__ == "__main__":
    root = tk.Tk()
    app = STFEditorApp(root)
    root.mainloop()