"""
main.py — точка входа проекта «Личная библиотека».

Запуск:  python main.py
Требования: только стандартная библиотека Python (tkinter, sqlite3, csv).
"""

import os
import csv
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "books.db")

STATUSES = {
    "want": "Хочу прочитать",
    "reading": "Читаю",
    "read": "Прочитано",
    "dropped": "Заброшено",
}
STATUS_ORDER = ["want", "reading", "read", "dropped"]

FORMATS = {"paper": "Бумажная", "ebook": "Электронная"}


# --------------------------------------------------------------------------
# Слой данных
# --------------------------------------------------------------------------
class DB:
    def __init__(self, path=DB_PATH):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._init_schema()

    def _init_schema(self):
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS books (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                title      TEXT NOT NULL,
                year       INTEGER,
                pages      INTEGER,
                format     TEXT DEFAULT 'paper',
                status     TEXT DEFAULT 'want',
                rating     INTEGER,
                notes      TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS authors (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS genres (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS book_authors (
                book_id   INTEGER NOT NULL REFERENCES books(id)   ON DELETE CASCADE,
                author_id INTEGER NOT NULL REFERENCES authors(id) ON DELETE CASCADE,
                PRIMARY KEY (book_id, author_id)
            );
            CREATE TABLE IF NOT EXISTS book_genres (
                book_id  INTEGER NOT NULL REFERENCES books(id)  ON DELETE CASCADE,
                genre_id INTEGER NOT NULL REFERENCES genres(id) ON DELETE CASCADE,
                PRIMARY KEY (book_id, genre_id)
            );
            CREATE INDEX IF NOT EXISTS idx_books_title  ON books(title);
            CREATE INDEX IF NOT EXISTS idx_books_status ON books(status);
            CREATE INDEX IF NOT EXISTS idx_books_year   ON books(year);
            """
        )
        self.conn.commit()

    # ----- книги -----
    def get_books(self, status=None, q=None, genre_id=None, year=None):
        sql = """
            SELECT b.id, b.title, b.year, b.pages, b.format, b.status,
                   b.rating, b.notes,
                   (SELECT GROUP_CONCAT(a.name, ', ')
                      FROM book_authors ba JOIN authors a ON a.id = ba.author_id
                     WHERE ba.book_id = b.id) AS authors,
                   (SELECT GROUP_CONCAT(g.name, ', ')
                      FROM book_genres bg JOIN genres g ON g.id = bg.genre_id
                     WHERE bg.book_id = b.id) AS genres
            FROM books b
            WHERE 1=1
        """
        params = []
        if status:
            sql += " AND b.status = ?"
            params.append(status)
        if q:
            sql += """ AND (b.title LIKE ? OR b.id IN (
                        SELECT ba.book_id FROM book_authors ba
                        JOIN authors a ON a.id = ba.author_id
                        WHERE a.name LIKE ?))"""
            like = f"%{q}%"
            params.extend([like, like])
        if genre_id:
            sql += " AND b.id IN (SELECT book_id FROM book_genres WHERE genre_id = ?)"
            params.append(genre_id)
        if year:
            sql += " AND b.year = ?"
            params.append(year)
        sql += " ORDER BY b.title COLLATE NOCASE"
        return self.conn.execute(sql, params).fetchall()

    def get_book(self, book_id):
        return self.conn.execute(
            "SELECT * FROM books WHERE id = ?", (book_id,)
        ).fetchone()

    def add_book(self, data, author_ids, genre_ids):
        cur = self.conn.execute(
            """INSERT INTO books (title, year, pages, format, status, rating, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                data["title"], data["year"], data["pages"], data["format"],
                data["status"], data["rating"], data["notes"],
            ),
        )
        book_id = cur.lastrowid
        self._set_links(book_id, author_ids, genre_ids)
        self.conn.commit()
        return book_id

    def update_book(self, book_id, data, author_ids, genre_ids):
        self.conn.execute(
            """UPDATE books SET title=?, year=?, pages=?, format=?,
                                status=?, rating=?, notes=? WHERE id=?""",
            (
                data["title"], data["year"], data["pages"], data["format"],
                data["status"], data["rating"], data["notes"], book_id,
            ),
        )
        self._set_links(book_id, author_ids, genre_ids)
        self.conn.commit()

    def delete_book(self, book_id):
        self.conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
        self.conn.commit()

    def update_status(self, book_id, status):
        self.conn.execute("UPDATE books SET status = ? WHERE id = ?", (status, book_id))
        self.conn.commit()

    def _set_links(self, book_id, author_ids, genre_ids):
        self.conn.execute("DELETE FROM book_authors WHERE book_id = ?", (book_id,))
        self.conn.execute("DELETE FROM book_genres  WHERE book_id = ?", (book_id,))
        self.conn.executemany(
            "INSERT INTO book_authors (book_id, author_id) VALUES (?, ?)",
            [(book_id, a) for a in author_ids],
        )
        self.conn.executemany(
            "INSERT INTO book_genres (book_id, genre_id) VALUES (?, ?)",
            [(book_id, g) for g in genre_ids],
        )

    def get_book_author_ids(self, book_id):
        rows = self.conn.execute(
            "SELECT author_id FROM book_authors WHERE book_id = ?", (book_id,)
        ).fetchall()
        return [r["author_id"] for r in rows]

    def get_book_genre_ids(self, book_id):
        rows = self.conn.execute(
            "SELECT genre_id FROM book_genres WHERE book_id = ?", (book_id,)
        ).fetchall()
        return [r["genre_id"] for r in rows]

    # ----- справочники -----
    def get_authors(self):
        return self.conn.execute("SELECT * FROM authors ORDER BY name COLLATE NOCASE").fetchall()

    def get_genres(self):
        return self.conn.execute("SELECT * FROM genres ORDER BY name COLLATE NOCASE").fetchall()

    def add_author(self, name):
        try:
            cur = self.conn.execute("INSERT INTO authors (name) VALUES (?)", (name.strip(),))
            self.conn.commit()
            return cur.lastrowid
        except sqlite3.IntegrityError:
            row = self.conn.execute("SELECT id FROM authors WHERE name = ?", (name.strip(),)).fetchone()
            return row["id"] if row else None

    def add_genre(self, name):
        try:
            cur = self.conn.execute("INSERT INTO genres (name) VALUES (?)", (name.strip(),))
            self.conn.commit()
            return cur.lastrowid
        except sqlite3.IntegrityError:
            row = self.conn.execute("SELECT id FROM genres WHERE name = ?", (name.strip(),)).fetchone()
            return row["id"] if row else None

    def delete_author(self, author_id):
        self.conn.execute("DELETE FROM authors WHERE id = ?", (author_id,))
        self.conn.commit()

    def delete_genre(self, genre_id):
        self.conn.execute("DELETE FROM genres WHERE id = ?", (genre_id,))
        self.conn.commit()

    def count_author_books(self, author_id):
        return self.conn.execute(
            "SELECT COUNT(*) c FROM book_authors WHERE author_id = ?", (author_id,)
        ).fetchone()["c"]

    def count_genre_books(self, genre_id):
        return self.conn.execute(
            "SELECT COUNT(*) c FROM book_genres WHERE genre_id = ?", (genre_id,)
        ).fetchone()["c"]

    def get_years(self):
        rows = self.conn.execute(
            "SELECT DISTINCT year FROM books WHERE year IS NOT NULL ORDER BY year DESC"
        ).fetchall()
        return [r["year"] for r in rows]

    # ----- статистика -----
    def stats_by_status(self):
        rows = self.conn.execute(
            "SELECT status, COUNT(*) c FROM books GROUP BY status"
        ).fetchall()
        return {r["status"]: r["c"] for r in rows}

    def stats_total(self):
        return self.conn.execute("SELECT COUNT(*) c FROM books").fetchone()["c"]

    def stats_avg_rating(self):
        row = self.conn.execute(
            "SELECT AVG(rating) a FROM books WHERE rating IS NOT NULL"
        ).fetchone()
        return round(row["a"], 2) if row["a"] else None

    def stats_by_genre(self):
        return self.conn.execute(
            """SELECT g.name, COUNT(*) c FROM book_genres bg
               JOIN genres g ON g.id = bg.genre_id
               GROUP BY g.id ORDER BY c DESC"""
        ).fetchall()

    def stats_by_year(self):
        return self.conn.execute(
            """SELECT year, COUNT(*) c FROM books
               WHERE year IS NOT NULL GROUP BY year ORDER BY year DESC"""
        ).fetchall()

    def close(self):
        self.conn.close()


# --------------------------------------------------------------------------
# UI: форма книги
# --------------------------------------------------------------------------
class BookForm(tk.Toplevel):
    def __init__(self, master, db, book_id=None, on_save=None):
        super().__init__(master)
        self.db = db
        self.book_id = book_id
        self.on_save = on_save
        self.title("Редактировать книгу" if book_id else "Новая книга")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        self.var_title = tk.StringVar()
        self.var_year = tk.StringVar()
        self.var_pages = tk.StringVar()
        self.var_format = tk.StringVar(value="paper")
        self.var_status = tk.StringVar(value="want")
        self.var_rating = tk.IntVar(value=0)
        self._build()

        if book_id:
            self._load()

        self.bind("<Escape>", lambda e: self.destroy())

    def _build(self):
        pad = {"padx": 8, "pady": 4}
        frm = ttk.Frame(self, padding=12)
        frm.grid(row=0, column=0, sticky="nsew")

        ttk.Label(frm, text="Название *").grid(row=0, column=0, sticky="w", **pad)
        self.ent_title = ttk.Entry(frm, textvariable=self.var_title, width=40)
        self.ent_title.grid(row=0, column=1, columnspan=2, sticky="we", **pad)

        ttk.Label(frm, text="Авторы").grid(row=1, column=0, sticky="nw", **pad)
        self.lst_authors = tk.Listbox(frm, selectmode=tk.MULTIPLE, height=4, exportselection=False)
        self.lst_authors.grid(row=1, column=1, sticky="we", **pad)
        ttk.Button(frm, text="+ Новый", command=self._add_author).grid(row=1, column=2, sticky="n", **pad)

        ttk.Label(frm, text="Жанры").grid(row=2, column=0, sticky="nw", **pad)
        self.lst_genres = tk.Listbox(frm, selectmode=tk.MULTIPLE, height=4, exportselection=False)
        self.lst_genres.grid(row=2, column=1, sticky="we", **pad)
        ttk.Button(frm, text="+ Новый", command=self._add_genre).grid(row=2, column=2, sticky="n", **pad)

        ttk.Label(frm, text="Год").grid(row=3, column=0, sticky="w", **pad)
        ttk.Entry(frm, textvariable=self.var_year, width=10).grid(row=3, column=1, sticky="w", **pad)

        ttk.Label(frm, text="Страниц").grid(row=3, column=1, sticky="e", **pad)
        ttk.Entry(frm, textvariable=self.var_pages, width=10).grid(row=3, column=2, sticky="w", **pad)

        ttk.Label(frm, text="Формат").grid(row=4, column=0, sticky="w", **pad)
        fmt = ttk.Frame(frm)
        fmt.grid(row=4, column=1, columnspan=2, sticky="w", **pad)
        for key, label in FORMATS.items():
            ttk.Radiobutton(fmt, text=label, value=key, variable=self.var_format).pack(side="left", padx=4)

        ttk.Label(frm, text="Статус").grid(row=5, column=0, sticky="w", **pad)
        cb_status = ttk.Combobox(
            frm, state="readonly", width=20,
            values=[STATUSES[s] for s in STATUS_ORDER],
        )
        cb_status.set(STATUSES[self.var_status.get()])
        cb_status.grid(row=5, column=1, sticky="w", **pad)
        cb_status.bind(
            "<<ComboboxSelected>>",
            lambda e: self.var_status.set(
                [k for k, v in STATUSES.items() if v == cb_status.get()][0]
            ),
        )

        ttk.Label(frm, text="Оценка").grid(row=6, column=0, sticky="w", **pad)
        rating_frm = ttk.Frame(frm)
        rating_frm.grid(row=6, column=1, columnspan=2, sticky="w", **pad)
        self.star_buttons = []
        for i in range(1, 6):
            btn = ttk.Button(rating_frm, text="☆", width=3, command=lambda v=i: self._set_rating(v))
            btn.pack(side="left")
            self.star_buttons.append(btn)

        ttk.Label(frm, text="Заметки").grid(row=7, column=0, sticky="nw", **pad)
        self.txt_notes = tk.Text(frm, width=40, height=4)
        self.txt_notes.grid(row=7, column=1, columnspan=2, sticky="we", **pad)

        btns = ttk.Frame(frm)
        btns.grid(row=8, column=0, columnspan=3, sticky="e", pady=(10, 0))
        ttk.Button(btns, text="Отмена", command=self.destroy).pack(side="left", padx=4)
        ttk.Button(btns, text="Сохранить", command=self._save).pack(side="left", padx=4)

        self._refresh_lists()
        self._set_rating(self.var_rating.get())
        self.ent_title.focus_set()

    def _refresh_lists(self):
        self.lst_authors.delete(0, tk.END)
        self._author_ids = []
        for a in self.db.get_authors():
            self._author_ids.append(a["id"])
            self.lst_authors.insert(tk.END, a["name"])

        self.lst_genres.delete(0, tk.END)
        self._genre_ids = []
        for g in self.db.get_genres():
            self._genre_ids.append(g["id"])
            self.lst_genres.insert(tk.END, g["name"])

    def _set_rating(self, value):
        self.var_rating.set(value)
        for i, btn in enumerate(self.star_buttons, start=1):
            btn.configure(text="★" if i <= value else "☆")

    def _add_author(self):
        name = tk.simpledialog.askstring("Новый автор", "Имя автора:", parent=self)
        if name and name.strip():
            self.db.add_author(name)
            self._refresh_lists()

    def _add_genre(self):
        name = tk.simpledialog.askstring("Новый жанр", "Название жанра:", parent=self)
        if name and name.strip():
            self.db.add_genre(name)
            self._refresh_lists()

    def _load(self):
        book = self.db.get_book(self.book_id)
        if not book:
            return
        self.var_title.set(book["title"])
        self.var_year.set(book["year"] or "")
        self.var_pages.set(book["pages"] or "")
        self.var_format.set(book["format"] or "paper")
        self.var_status.set(book["status"] or "want")
        self._set_rating(book["rating"] or 0)
        self.txt_notes.delete("1.0", tk.END)
        self.txt_notes.insert("1.0", book["notes"] or "")

        for aid in self.db.get_book_author_ids(self.book_id):
            if aid in self._author_ids:
                self.lst_authors.selection_set(self._author_ids.index(aid))
        for gid in self.db.get_book_genre_ids(self.book_id):
            if gid in self._genre_ids:
                self.lst_genres.selection_set(self._genre_ids.index(gid))

    def _save(self):
        title = self.var_title.get().strip()
        if not title:
            messagebox.showwarning("Ошибка", "Название книги обязательно.", parent=self)
            self.ent_title.focus_set()
            return

        year = self.var_year.get().strip()
        if year and not year.isdigit():
            messagebox.showwarning("Ошибка", "Год должен быть числом.", parent=self)
            return
        pages = self.var_pages.get().strip()
        if pages and not pages.isdigit():
            messagebox.showwarning("Ошибка", "Количество страниц должно быть числом.", parent=self)
            return

        data = {
            "title": title,
            "year": int(year) if year else None,
            "pages": int(pages) if pages else None,
            "format": self.var_format.get(),
            "status": self.var_status.get(),
            "rating": self.var_rating.get() or None,
            "notes": self.txt_notes.get("1.0", tk.END).strip() or None,
        }
        author_ids = [self._author_ids[i] for i in self.lst_authors.curselection()]
        genre_ids = [self._genre_ids[i] for i in self.lst_genres.curselection()]

        if self.book_id:
            self.db.update_book(self.book_id, data, author_ids, genre_ids)
        else:
            self.db.add_book(data, author_ids, genre_ids)

        if self.on_save:
            self.on_save()
        self.destroy()


# --------------------------------------------------------------------------
# UI: окно справочников
# --------------------------------------------------------------------------
class RefWindow(tk.Toplevel):
    def __init__(self, master, db, kind):
        super().__init__(master)
        self.db = db
        self.kind = kind
        self.title("Авторы" if kind == "authors" else "Жанры")
        self.geometry("420x360")
        self.transient(master)
        self.grab_set()
        self._build()
        self._refresh()

    def _build(self):
        frm = ttk.Frame(self, padding=8)
        frm.pack(fill="both", expand=True)

        self.tree = ttk.Treeview(frm, columns=("name", "count"), show="headings")
        self.tree.heading("name", text="Название")
        self.tree.heading("count", text="Книг")
        self.tree.column("name", width=280)
        self.tree.column("count", width=60, anchor="center")
        self.tree.pack(fill="both", expand=True)

        btns = ttk.Frame(frm)
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="+ Добавить", command=self._add).pack(side="left")
        ttk.Button(btns, text="Удалить", command=self._delete).pack(side="left", padx=4)
        ttk.Button(btns, text="Закрыть", command=self.destroy).pack(side="right")

    def _refresh(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        rows = self.db.get_authors() if self.kind == "authors" else self.db.get_genres()
        for r in rows:
            count = (
                self.db.count_author_books(r["id"])
                if self.kind == "authors"
                else self.db.count_genre_books(r["id"])
            )
            self.tree.insert("", tk.END, iid=str(r["id"]), values=(r["name"], count))

    def _add(self):
        label = "автора" if self.kind == "authors" else "жанра"
        name = tk.simpledialog.askstring("Добавить", f"Имя {label}:", parent=self)
        if name and name.strip():
            if self.kind == "authors":
                self.db.add_author(name)
            else:
                self.db.add_genre(name)
            self._refresh()

    def _delete(self):
        sel = self.tree.selection()
        if not sel:
            return
        item = sel[0]
        name = self.tree.item(item, "values")[0]
        count = int(self.tree.item(item, "values")[1])
        if count:
            messagebox.showwarning(
                "Нельзя удалить",
                f"«{name}» привязан к {count} книг(ам). Сначала отвяжите его.",
                parent=self,
            )
            return
        if messagebox.askyesno("Удаление", f"Удалить «{name}»?", parent=self):
            if self.kind == "authors":
                self.db.delete_author(int(item))
            else:
                self.db.delete_genre(int(item))
            self._refresh()


# --------------------------------------------------------------------------
# UI: статистика
# --------------------------------------------------------------------------
class StatsWindow(tk.Toplevel):
    def __init__(self, master, db):
        super().__init__(master)
        self.db = db
        self.title("Статистика")
        self.geometry("520x460")
        self.transient(master)
        self._build()

    def _build(self):
        frm = ttk.Frame(self, padding=12)
        frm.pack(fill="both", expand=True)

        total = self.db.stats_total()
        avg = self.db.stats_avg_rating()
        by_status = self.db.stats_by_status()

        ttk.Label(
            frm,
            text=f"Всего книг: {total}    Средняя оценка: {avg if avg else '—'}",
            font=("TkDefaultFont", 11, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        for s in STATUS_ORDER:
            ttk.Label(frm, text=f"{STATUSES[s]}: {by_status.get(s, 0)}").pack(anchor="w")

        ttk.Separator(frm).pack(fill="x", pady=10)

        ttk.Label(frm, text="По жанрам:", font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        for r in self.db.stats_by_genre():
            ttk.Label(frm, text=f"  {r['name']} — {r['c']}").pack(anchor="w")

        ttk.Separator(frm).pack(fill="x", pady=10)

        ttk.Label(frm, text="По годам:", font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        for r in self.db.stats_by_year():
            ttk.Label(frm, text=f"  {r['year']} — {r['c']}").pack(anchor="w")


# --------------------------------------------------------------------------
# UI: главное окно
# --------------------------------------------------------------------------
class MainWindow(tk.Tk):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.current_status = None
        self.var_search = tk.StringVar()
        self.var_genre = tk.StringVar(value="Все жанры")
        self.var_year = tk.StringVar(value="Все годы")
        self.title("Личная библиотека")
        self.geometry("980x560")
        self.minsize(760, 420)
        self._build()
        self._refresh_nav()
        self._refresh_table()

    # ----- построение -----
    def _build(self):
        # меню
        menubar = tk.Menu(self)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Экспорт в CSV…", command=self._export_csv)
        file_menu.add_separator()
        file_menu.add_command(label="Выход", command=self.destroy)
        menubar.add_cascade(label="Файл", menu=file_menu)
        self.config(menu=menubar)

        # верхняя панель
        top = ttk.Frame(self, padding=(8, 6))
        top.pack(fill="x")
        ttk.Label(top, text="Поиск:").pack(side="left")
        ent = ttk.Entry(top, textvariable=self.var_search, width=28)
        ent.pack(side="left", padx=(4, 12))
        ent.bind("<Return>", lambda e: self._refresh_table())
        self.var_search.trace_add("write", lambda *a: self._refresh_table())

        ttk.Label(top, text="Жанр:").pack(side="left")
        self.cb_genre = ttk.Combobox(top, textvariable=self.var_genre, state="readonly", width=16)
        self.cb_genre.pack(side="left", padx=4)
        self.cb_genre.bind("<<ComboboxSelected>>", lambda e: self._refresh_table())

        ttk.Label(top, text="Год:").pack(side="left")
        self.cb_year = ttk.Combobox(top, textvariable=self.var_year, state="readonly", width=8)
        self.cb_year.pack(side="left", padx=4)
        self.cb_year.bind("<<ComboboxSelected>>", lambda e: self._refresh_table())

        ttk.Button(top, text="+ Добавить книгу", command=self._add_book).pack(side="right")

        # основная область
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        nav = ttk.Frame(body, width=180, padding=(8, 6))
        nav.pack(side="left", fill="y")
        nav.pack_propagate(False)
        ttk.Label(nav, text="Библиотека", font=("TkDefaultFont", 10, "bold")).pack(anchor="w", pady=(0, 6))
        self.nav_buttons = {}
        for key in [None] + STATUS_ORDER:
            label = "Все книги" if key is None else STATUSES[key]
            btn = ttk.Button(nav, text=label, command=lambda k=key: self._set_status(k))
            btn.pack(fill="x", pady=2)
            self.nav_buttons[key] = btn
        ttk.Separator(nav).pack(fill="x", pady=8)
        ttk.Button(nav, text="Статистика", command=self._open_stats).pack(fill="x", pady=2)
        ttk.Button(nav, text="Авторы", command=lambda: self._open_refs("authors")).pack(fill="x", pady=2)
        ttk.Button(nav, text="Жанры", command=lambda: self._open_refs("genres")).pack(fill="x", pady=2)

        table_frm = ttk.Frame(body, padding=(0, 0, 8, 8))
        table_frm.pack(side="left", fill="both", expand=True)

        cols = ("title", "authors", "genres", "year", "status", "rating")
        self.tree = ttk.Treeview(table_frm, columns=cols, show="headings")
        headings = {
            "title": "Название", "authors": "Автор", "genres": "Жанр",
            "year": "Год", "status": "Статус", "rating": "★",
        }
        widths = {"title": 240, "authors": 150, "genres": 130, "year": 60, "status": 110, "rating": 50}
        for c in cols:
            self.tree.heading(c, text=headings[c], command=lambda col=c: self._sort_by(col))
            self.tree.column(c, width=widths[c], anchor="w" if c not in ("year", "rating") else "center")

        vsb = ttk.Scrollbar(table_frm, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self.tree.bind("<Double-1>", lambda e: self._edit_selected())
        self.tree.bind("<Button-3>", self._context_menu)

        self.status_var = tk.StringVar(value="Готово")
        ttk.Label(self, textvariable=self.status_var, anchor="w", padding=(8, 2)).pack(fill="x", side="bottom")

    # ----- обновление -----
    def _refresh_nav(self):
        counts = self.db.stats_by_status()
        total = self.db.stats_total()
        for key, btn in self.nav_buttons.items():
            if key is None:
                btn.configure(text=f"Все книги ({total})")
            else:
                btn.configure(text=f"{STATUSES[key]} ({counts.get(key, 0)})")
        self._refresh_filters()

    def _refresh_filters(self):
        genres = ["Все жанры"] + [g["name"] for g in self.db.get_genres()]
        self.cb_genre["values"] = genres
        if self.var_genre.get() not in genres:
            self.var_genre.set("Все жанры")
        years = ["Все годы"] + [str(y) for y in self.db.get_years()]
        self.cb_year["values"] = years
        if self.var_year.get() not in years:
            self.var_year.set("Все годы")

    def _current_genre_id(self):
        name = self.var_genre.get()
        if name == "Все жанры":
            return None
        for g in self.db.get_genres():
            if g["name"] == name:
                return g["id"]
        return None

    def _refresh_table(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        year = self.var_year.get()
        year_val = int(year) if year and year != "Все годы" else None
        rows = self.db.get_books(
            status=self.current_status,
            q=self.var_search.get().strip() or None,
            genre_id=self._current_genre_id(),
            year=year_val,
        )
        for r in rows:
            self.tree.insert(
                "", tk.END, iid=str(r["id"]),
                values=(
                    r["title"],
                    r["authors"] or "—",
                    r["genres"] or "—",
                    r["year"] or "",
                    STATUSES.get(r["status"], r["status"]),
                    "★" * (r["rating"] or 0) if r["rating"] else "",
                ),
            )
        self.status_var.set(f"Показано книг: {len(rows)}")

    def _set_status(self, status):
        self.current_status = status
        self._refresh_table()

    def _sort_by(self, col):
        # простая сортировка: собираем данные и переставляем
        items = [(self.tree.set(i, col), i) for i in self.tree.get_children("")]
        reverse = getattr(self, "_sort_reverse", {}).get(col, False)

        def key(x):
            v = x[0]
            try:
                return (0, int(v))
            except ValueError:
                return (1, v.lower())

        items.sort(key=key, reverse=reverse)
        for idx, (_, iid) in enumerate(items):
            self.tree.move(iid, "", idx)
        if not hasattr(self, "_sort_reverse"):
            self._sort_reverse = {}
        self._sort_reverse[col] = not reverse

    # ----- действия -----
    def _add_book(self):
        BookForm(self, self.db, on_save=self._after_change)

    def _edit_selected(self):
        sel = self.tree.selection()
        if not sel:
            return
        book_id = int(sel[0])
        BookForm(self, self.db, book_id=book_id, on_save=self._after_change)

    def _context_menu(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        self.tree.selection_set(iid)
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Редактировать", command=self._edit_selected)
        sub = tk.Menu(menu, tearoff=0)
        for key in STATUS_ORDER:
            sub.add_command(
                label=STATUSES[key],
                command=lambda k=key: self._change_status(int(iid), k),
            )
        menu.add_cascade(label="Сменить статус", menu=sub)
        menu.add_separator()
        menu.add_command(label="Удалить", command=self._delete_selected)
        menu.tk_popup(event.x_root, event.y_root)

    def _change_status(self, book_id, status):
        self.db.update_status(book_id, status)
        self._after_change()

    def _delete_selected(self):
        sel = self.tree.selection()
        if not sel:
            return
        book_id = int(sel[0])
        book = self.db.get_book(book_id)
        if not book:
            return
        if messagebox.askyesno("Удаление", f"Удалить «{book['title']}»? Действие необратимо."):
            self.db.delete_book(book_id)
            self._after_change()

    def _after_change(self):
        self._refresh_nav()
        self._refresh_table()

    def _open_stats(self):
        StatsWindow(self, self.db)

    def _open_refs(self, kind):
        win = RefWindow(self, self.db, kind)
        win.wait_window()
        self._after_change()

    def _export_csv(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
            initialfile="library.csv",
        )
        if not path:
            return
        rows = self.db.get_books()
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["Название", "Авторы", "Жанры", "Год", "Страниц", "Формат", "Статус", "Оценка", "Заметки"])
                for r in rows:
                    writer.writerow([
                        r["title"], r["authors"] or "", r["genres"] or "",
                        r["year"] or "", r["pages"] or "",
                        FORMATS.get(r["format"], r["format"]),
                        STATUSES.get(r["status"], r["status"]),
                        r["rating"] or "", r["notes"] or "",
                    ])
            self.status_var.set(f"Экспортировано в {path}")
        except OSError as e:
            messagebox.showerror("Ошибка экспорта", str(e))


# --------------------------------------------------------------------------
# Точка входа
# --------------------------------------------------------------------------
def main():
    # импорт simpledialog здесь, чтобы не загромождать шапку
    from tkinter import simpledialog  # noqa: F401
    tk.simpledialog = simpledialog

    db = DB()
    try:
        app = MainWindow(db)
        app.mainloop()
    finally:
        db.close()


if __name__ == "__main__":
    main()
