"""
Cursor pagination for /api/v1/ lists.

Why a cursor and not ?page=3: jobs are created all the time. With page
numbers, a new job pushes every row down by one, so a client walking the
pages sees one job twice. A cursor says "rows after this one", so pages
stay stable while new jobs arrive, and the database query stays a fast
index range scan however deep the client goes, instead of an OFFSET that
reads and throws away every earlier row.
"""

from rest_framework.pagination import CursorPagination


class JobCursorPagination(CursorPagination):
    ordering = "-created_at"  # newest first, the same order as the website
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
