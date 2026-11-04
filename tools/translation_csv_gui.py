#!/usr/bin/env python3
"""Local translation editor. Run with Python 3.11+ and Tk support."""
from pathlib import Path
import queue
import subprocess
import sys
import threading

from translation_editor import ScriptDocument, build_command

ROOT = Path(__file__).resolve().parents[1]


def main():
    if sys.version_info < (3, 11):
        print('The editor requires Python 3.11 or newer with Tk support.', file=sys.stderr)
        return 1
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError:
        print('The editor requires Python with Tk support. Run ./setup.sh, then '
              '.venv/bin/python tools/translation_gui.py from the repository root.',
              file=sys.stderr)
        return 1

    class Editor:
        def __init__(self, window):
            self.window = window
            self.document = None
            self.selected = None
            self.loading = False
            self.busy = False
            self.events = queue.Queue()
            self.variables = {}
            self.widgets = []
            self.games = sorted(p.parent.name for p in (ROOT / 'games').glob('*/script.csv'))
            window.title('roo.lang | Translation editor')
            window.geometry('1100x800')
            window.minsize(850, 650)
            window.protocol('WM_DELETE_WINDOW', self.close)
            shell = ttk.Frame(window, padding=16)
            shell.pack(fill='both', expand=True)
            toolbar = ttk.Frame(shell)
            toolbar.pack(fill='x')
            ttk.Label(toolbar, text='Translation packs', font=('TkDefaultFont', 18, 'bold')).pack(side='left')
            self.game = tk.StringVar()
            self.game_picker = ttk.Combobox(toolbar, textvariable=self.game, values=self.games,
                                           state='readonly', width=16)
            self.game_picker.pack(side='left', padx=18)
            self.game_picker.bind('<<ComboboxSelected>>', self.choose_game)
            self.widgets.append(self.game_picker)
            self.save_button = ttk.Button(toolbar, text='Save CSV', command=self.save)
            self.save_button.pack(side='right')
            self.widgets.append(self.save_button)
            self.description = ttk.Label(shell, wraplength=1000)
            self.description.pack(fill='x', pady=(12, 8))
            search = ttk.Frame(shell)
            search.pack(fill='x', pady=(0, 8))
            ttk.Label(search, text='Search').pack(side='left')
            self.query = tk.StringVar()
            self.search_entry = ttk.Entry(search, textvariable=self.query)
            self.search_entry.pack(side='left', fill='x', expand=True, padx=8)
            self.search_entry.bind('<Return>', lambda e: self.refresh())
            filter_button = ttk.Button(search, text='Filter', command=self.refresh)
            filter_button.pack(side='left')
            self.widgets.extend([self.search_entry, filter_button])
            self.widgets.append(ttk.Button(search, text='Add row', command=self.add_row))
            self.widgets[-1].pack(side='left', padx=8)
            self.widgets.append(ttk.Button(search, text='Delete row', command=self.delete_row))
            self.widgets[-1].pack(side='left')
            body = ttk.Panedwindow(shell, orient='horizontal')
            body.pack(fill='both', expand=True)
            listing = ttk.Frame(body)
            self.tree = ttk.Treeview(listing, columns=('id', 'english'), show='headings', selectmode='browse')
            self.tree.heading('id', text='ID')
            self.tree.heading('english', text='Translation')
            self.tree.column('id', width=120)
            self.tree.column('english', width=260)
            scroll = ttk.Scrollbar(listing, orient='vertical', command=self.tree.yview)
            self.tree.configure(yscrollcommand=scroll.set)
            self.tree.pack(side='left', fill='both', expand=True)
            scroll.pack(side='right', fill='y')
            self.tree.bind('<<TreeviewSelect>>', self.select_row)
            body.add(listing, weight=1)
            self.form = ttk.Frame(body, padding=(16, 0, 0, 0))
            body.add(self.form, weight=1)
            self.status = tk.StringVar()
            ttk.Label(shell, textvariable=self.status).pack(fill='x', pady=(8, 0))
            build = ttk.LabelFrame(shell, text='Build and check pack', padding=10)
            build.pack(fill='x', pady=10)
            self.image = tk.StringVar()
            self.output = tk.StringVar(value=str(ROOT / 'build' / 'rayearth'))
            for row, (label, variable, callback) in enumerate([
                ('Disc image', self.image, self.pick_image),
                ('Output folder', self.output, self.pick_output),
            ]):
                ttk.Label(build, text=label).grid(row=row, column=0, sticky='w', pady=3)
                entry = ttk.Entry(build, textvariable=variable)
                entry.grid(row=row, column=1, sticky='ew', padx=8)
                button = ttk.Button(build, text='Browse…', command=callback)
                button.grid(row=row, column=2)
                self.widgets.extend([entry, button])
            build.columnconfigure(1, weight=1)
            self.build_button = ttk.Button(build, text='Save, build & check', command=self.build)
            self.build_button.grid(row=0, column=3, rowspan=2, padx=(12, 0))
            self.log = tk.Text(shell, height=6, wrap='word', state='disabled')
            self.log.pack(fill='x')
            self.game.set('rayearth' if 'rayearth' in self.games else self.games[0])
            self.load_game()
            window.bind('<Control-s>', lambda e: self.save())
            window.bind('<Command-s>', lambda e: self.save())
            window.after(100, self.poll)

        def confirm_discard(self):
            if self.document:
                self.capture()
            return not self.document or not self.document.dirty or messagebox.askyesno(
                'Unsaved translation', 'Discard unsaved edits?', parent=self.window)

        def choose_game(self, event=None):
            if self.busy or not self.confirm_discard():
                self.game.set(self.document.path.parent.name)
                return
            self.load_game()

        def load_game(self):
            try:
                document = ScriptDocument.load(ROOT / 'games' / self.game.get() / 'script.csv')
            except (OSError, ValueError) as error:
                messagebox.showerror('Cannot open script', str(error), parent=self.window)
                if self.document:
                    self.game.set(self.document.path.parent.name)
                return
            self.document = document
            self.selected = None
            self.query.set('')
            self.variables.clear()
            self.field_widgets = []
            for child in self.form.winfo_children():
                child.destroy()
            for field in self.document.fields:
                ttk.Label(self.form, text=field.capitalize()).pack(anchor='w')
                if field in ('english', 'japanese', 'note'):
                    widget = tk.Text(self.form, height=2, wrap='word', undo=True)
                    widget.bind('<<Modified>>', self.edit_text)
                else:
                    variable = tk.StringVar()
                    variable.trace_add('write', self.edit_entry)
                    self.variables[field] = variable
                    widget = ttk.Entry(self.form, textvariable=variable)
                widget.pack(fill='x', pady=(0, 5))
                self.field_widgets.append((field, widget))
            self.preview = ttk.Label(self.form, text='', background='#171d27', foreground='white',
                                     font=('Courier', 12), anchor='center', padding=14)
            self.preview.pack(fill='x', pady=(6, 0))
            self.validation = ttk.Label(self.form, wraplength=430)
            self.validation.pack(fill='x', pady=6)
            subtitle = 'cue' in self.document.fields
            self.description.configure(text=(
                'Rayearth • Japan GS-9018 V1.007 • Movie subtitles\n'
                'Use | for a line break. Two lines, 28 ASCII characters per line. Timing uses frames.'
                if subtitle else
                f'{self.game.get().capitalize()} • Research prototype\n'
                'Edit translation sources here. Pack builds require verified game-specific runtime support.'))
            self.refresh()
            self.update_status()

        def refresh(self):
            self.loading = True
            self.tree.delete(*self.tree.get_children())
            query = self.query.get().casefold()
            for index, row in enumerate(self.document.rows):
                if not query or any(query in value.casefold() for value in row.values()):
                    self.tree.insert('', 'end', iid=str(index), values=(row.get('id'), row.get('english')))
            children = self.tree.get_children()
            target = str(self.selected)
            self.loading = False
            if children:
                self.tree.selection_set(target if target in children else children[0])
            else:
                self.selected = None
                self.populate()

        def select_row(self, event=None):
            if self.loading:
                return
            selection = self.tree.selection()
            self.selected = int(selection[0]) if selection else None
            self.populate()

        def populate(self):
            self.loading = True
            row = self.document.rows[self.selected] if self.selected is not None else {}
            for field, widget in self.field_widgets:
                widget.configure(state='normal')
                if field in self.variables:
                    self.variables[field].set(row.get(field, ''))
                else:
                    widget.delete('1.0', 'end')
                    widget.insert('1.0', row.get(field, ''))
                    widget.edit_modified(False)
                    widget.edit_reset()
                if self.busy or self.selected is None:
                    widget.configure(state='disabled')
            self.loading = False
            self.update_status()

        def edit_text(self, event):
            widget = event.widget
            if widget.edit_modified():
                widget.edit_modified(False)
                self.capture()

        def edit_entry(self, *args):
            self.capture()

        def capture(self):
            if self.loading or self.busy or self.selected is None:
                return
            row = self.document.rows[self.selected]
            for field, widget in self.field_widgets:
                row[field] = self.variables[field].get() if field in self.variables else widget.get('1.0', 'end-1c')
            if self.tree.exists(str(self.selected)):
                self.tree.item(str(self.selected), values=(row.get('id'), row.get('english')))
            self.update_status()

        def update_status(self):
            errors = self.document.validate()
            self.status.set(f'{len(self.document.rows)} rows · {len(errors)} issues · '
                            + ('Unsaved edits' if self.document.dirty else 'Saved'))
            row = self.document.rows[self.selected] if self.selected is not None else {}
            self.preview.configure(text=row.get('english', '').replace('|', '\n') or 'Subtitle preview')
            self.validation.configure(text='\n'.join(errors[:3]) + (
                f'\n+ {len(errors) - 3} more issues' if len(errors) > 3 else '') or 'Script is valid.')
            self.build_button.configure(state='normal' if self.game.get() == 'rayearth' and not self.busy else 'disabled')
            self.window.title(('• ' if self.document.dirty else '') + 'roo.lang | ' + self.game.get())

        def add_row(self):
            if self.busy:
                return
            row = dict.fromkeys(self.document.fields, '')
            ids = {r['id'] for r in self.document.rows}
            index = 1
            while f'new_{index}' in ids:
                index += 1
            row['id'] = f'new_{index}'
            if 'cue' in row:
                row.update(cue='1', start='0', end='60')
            self.document.rows.append(row)
            self.selected = len(self.document.rows) - 1
            self.query.set('')
            self.refresh()
            self.update_status()

        def delete_row(self):
            if self.busy or self.selected is None:
                return
            if messagebox.askyesno('Delete row', 'Delete the selected translation row?', parent=self.window):
                del self.document.rows[self.selected]
                self.selected = None
                self.refresh()
                self.update_status()

        def save(self):
            if self.busy:
                return False
            self.capture()
            try:
                self.document.save()
            except (OSError, ValueError) as error:
                messagebox.showerror('Cannot save script', str(error), parent=self.window)
                return False
            self.update_status()
            return True

        def pick_image(self):
            path = filedialog.askopenfilename(title='Select matching local Saturn image',
                                             filetypes=[('Saturn disc image', '*.cue *.iso'), ('All files', '*')])
            if path:
                self.image.set(path)

        def pick_output(self):
            path = filedialog.askdirectory(title='Pack output folder')
            if path:
                self.output.set(path)

        def append_log(self, text):
            self.log.configure(state='normal')
            self.log.insert('end', text)
            self.log.see('end')
            self.log.configure(state='disabled')

        def build(self):
            if self.busy or self.game.get() != 'rayearth':
                return
            self.capture()
            errors = self.document.validate()
            if errors:
                messagebox.showerror('Fix script before building', '\n'.join(errors), parent=self.window)
                return
            image = Path(self.image.get()).expanduser()
            if not image.is_file() or image.suffix.lower() not in ('.cue', '.iso'):
                messagebox.showerror('Disc image required', 'Choose your local matching .cue or .iso image.', parent=self.window)
                return
            if not self.output.get().strip():
                messagebox.showerror('Output required', 'Choose an output folder.', parent=self.window)
                return
            if not self.save():
                return
            command = build_command(ROOT, image.resolve(), Path(self.output.get()).expanduser().resolve())
            self.busy = True
            for widget in self.widgets:
                widget.configure(state='disabled')
            self.populate()
            self.append_log('\nBuilding Rayearth pack; compiler and image checks follow.\n')
            threading.Thread(target=self.run_build, args=(command,), daemon=True).start()

        def run_build(self, command):
            try:
                with subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      text=True, encoding='utf-8', errors='replace', bufsize=1) as process:
                    for line in process.stdout:
                        self.events.put(('log', line))
                    self.events.put(('done', process.wait()))
            except OSError as error:
                self.events.put(('log', str(error) + '\n'))
                self.events.put(('done', -1))

        def poll(self):
            while True:
                try:
                    kind, value = self.events.get_nowait()
                except queue.Empty:
                    break
                if kind == 'log':
                    self.append_log(value)
                else:
                    self.busy = False
                    for widget in self.widgets:
                        widget.configure(state='normal')
                    self.game_picker.configure(state='readonly')
                    self.populate()
                    self.append_log('Pack built and checked.\n' if value == 0 else
                                    f'Build failed (exit {value}). See output above.\n')
            self.window.after(100, self.poll)

        def close(self):
            if self.busy:
                messagebox.showinfo('Build running', 'Wait for the build to finish before closing.', parent=self.window)
            elif self.confirm_discard():
                self.window.destroy()

    try:
        window = tk.Tk()
    except tk.TclError as error:
        print(f'Cannot open the desktop editor: {error}', file=sys.stderr)
        return 1
    Editor(window)
    window.mainloop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
