"use client";

import { useCallback, useMemo, useState } from "react";

export function usePagination<T>(items: T[], pageSize = 10) {
  const [page, setPage] = useState(1);

  const totalPages = Math.max(1, Math.ceil(items.length / pageSize));

  const safePage = Math.min(page, totalPages);

  const paginatedItems = useMemo(() => {
    const start = (safePage - 1) * pageSize;
    return items.slice(start, start + pageSize);
  }, [items, safePage, pageSize]);

  const goToPage = useCallback((nextPage: number) => {
    setPage((current) => {
      const max = Math.max(1, Math.ceil(items.length / pageSize));
      return Math.min(Math.max(1, nextPage), max);
    });
  }, [items.length, pageSize]);

  const resetPage = useCallback(() => setPage(1), []);

  return {
    page: safePage,
    totalPages,
    paginatedItems,
    goToPage,
    resetPage,
    totalItems: items.length,
    pageSize,
  };
}
