"""
tests.py — автотесты проекта «Личная библиотека».

Запуск:  python -m unittest tests -v
"""

import unittest
from main import DB, STATUSES


class DBTestCase(unittest.TestCase):
    def setUp(self):
        self.db = DB(":memory:")

    def tearDown(self):
        self.db.close()

    # ----- CRUD книг -----
    def test_add_book(self):
        bid = self.db.add_book(
            {"title": "Дюна", "year": 1965, "pages": 600, "format": "paper",
             "status": "read", "rating": 5, "notes": None}, [], [])
        book = self.db.get_book(bid)
        self.assertIsNotNone(book)
        self.assertEqual(book["title"], "Дюна")

    def test_update_book(self):
        bid = self.db.add_book(
            {"title": "1984", "year": 1949, "pages": 300, "format": "paper",
             "status": "want", "rating": None, "notes": None}, [], [])
        self.db.update_book(bid, {"title": "1984", "year": 1949, "pages": 320,
                                  "format": "ebook", "status": "read",
                                  "rating": 5, "notes": "Антиутопия"}, [], [])
        book = self.db.get_book(bid)
        self.assertEqual(book["status"], "read")
        self.assertEqual(book["pages"], 320)

    def test_delete_book(self):
        bid = self.db.add_book(
            {"title": "Тест", "year": None, "pages": None, "format": "paper",
             "status": "want", "rating": None, "notes": None}, [], [])
        self.db.delete_book(bid)
        self.assertIsNone(self.db.get_book(bid))

    # ----- связи -----
    def test_book_with_authors_and_genres(self):
        a1 = self.db.add_author("Булгаков")
        a2 = self.db.add_author("Пушкин")
        g1 = self.db.add_genre("Роман")
        g2 = self.db.add_genre("Мистика")
        bid = self.db.add_book(
            {"title": "Мастер и Маргарита", "year": 1967, "pages": 480,
             "format": "paper", "status": "read", "rating": 5, "notes": None},
            [a1, a2], [g1, g2])
        self.assertEqual(sorted(self.db.get_book_author_ids(bid)), sorted([a1, a2]))
        self.assertEqual(sorted(self.db.get_book_genre_ids(bid)), sorted([g1, g2]))

    def test_cascade_on_book_delete(self):
        a1 = self.db.add_author("Автор")
        g1 = self.db.add_genre("Жанр")
        bid = self.db.add_book(
            {"title": "Книга", "year": None, "pages": None, "format": "paper",
             "status": "want", "rating": None, "notes": None}, [a1], [g1])
        self.db.delete_book(bid)
        self.assertEqual(self.db.get_book_author_ids(bid), [])
        self.assertEqual(self.db.get_book_genre_ids(bid), [])

    # ----- справочники -----
    def test_duplicate_author(self):
        a1 = self.db.add_author("Толстой")
        a2 = self.db.add_author("Толстой")
        self.assertEqual(a1, a2)

    # ----- поиск и фильтры -----
    def test_search_by_title_and_author(self):
        a1 = self.db.add_author("Оруэлл")
        self.db.add_book(
            {"title": "1984", "year": 1949, "pages": 300, "format": "paper",
             "status": "read", "rating": 5, "notes": None}, [a1], [])
        self.db.add_book(
            {"title": "Дюна", "year": 1965, "pages": 600, "format": "paper",
             "status": "want", "rating": None, "notes": None}, [], [])
        self.assertEqual(len(self.db.get_books(q="1984")), 1)
        self.assertEqual(len(self.db.get_books(q="Оруэлл")), 1)

    def test_filter_by_status(self):
        self.db.add_book(
            {"title": "A", "year": None, "pages": None, "format": "paper",
             "status": "read", "rating": None, "notes": None}, [], [])
        self.db.add_book(
            {"title": "B", "year": None, "pages": None, "format": "paper",
             "status": "want", "rating": None, "notes": None}, [], [])
        self.assertEqual(len(self.db.get_books(status="read")), 1)

    # ----- статистика -----
    def test_stats(self):
        for status in ["read", "read", "want"]:
            self.db.add_book(
                {"title": f"Книга {status}", "year": 2020, "pages": 100,
                 "format": "paper", "status": status, "rating": 4, "notes": None},
                [], [])
        self.assertEqual(self.db.stats_total(), 3)
        by_status = self.db.stats_by_status()
        self.assertEqual(by_status.get("read"), 2)
        self.assertEqual(by_status.get("want"), 1)
        self.assertEqual(self.db.stats_avg_rating(), 4.0)

    # ----- смена статуса -----
    def test_update_status(self):
        bid = self.db.add_book(
            {"title": "Книга", "year": None, "pages": None, "format": "paper",
             "status": "want", "rating": None, "notes": None}, [], [])
        self.db.update_status(bid, "reading")
        self.assertEqual(self.db.get_book(bid)["status"], "reading")

    # ----- безопасность -----
    def test_sql_injection_in_search(self):
        self.db.add_book(
            {"title": "Нормальная книга", "year": None, "pages": None,
             "format": "paper", "status": "want", "rating": None, "notes": None},
            [], [])
        # попытка инъекции не должна ломать БД
        rows = self.db.get_books(q="'; DROP TABLE books; --")
        self.assertEqual(len(rows), 0)
        self.assertEqual(self.db.stats_total(), 1)


if __name__ == "__main__":
    unittest.main()
