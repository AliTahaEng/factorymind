'use client';

import { useEffect, useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { getInspections } from '@/lib/api';

export function useInspections(initialPage = 1, pageSize = 20) {
  const [page, setPage] = useState(initialPage);
  const [search, setSearch] = useState('');
  const [typed, setTyped] = useState('');

  // Ask once the typing pauses, and from the first page of the new result
  useEffect(() => {
    if (typed.trim() === search) return;
    const timer = setTimeout(() => {
      setSearch(typed.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [typed, search]);

  const { data, isLoading, isError, error } = useQuery({
    queryKey: ['inspections', page, pageSize, search],
    queryFn: () => getInspections(page, pageSize, search),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
  });

  return {
    inspections: data?.items ?? [],
    total: data?.total ?? 0,
    page,
    setPage,
    typed,
    setTyped,
    isLoading,
    isError,
    error,
  };
}
