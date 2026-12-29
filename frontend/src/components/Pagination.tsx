import type { ReactNode } from "react";
import { Link, useLocation } from "react-router";

export const PAGE_SIZE = 20;
// The API skips at most one million items.
export const MAX_PAGE = 1_000_000 / PAGE_SIZE + 1;

/** The page from the address. Anything that cannot be a page means the first one. */
export function readPage(text: string | null): number {
  if (!text || !/^[1-9][0-9]*$/.test(text)) return 1;
  const page = Number(text);
  return page <= MAX_PAGE ? page : 1;
}

/** The same address, filters included, at another page. */
export function PageLink(props: { page: number; onClick: () => void; children: ReactNode }) {
  const parameters = new URLSearchParams(useLocation().search);
  if (props.page === 1) parameters.delete("page");
  else parameters.set("page", String(props.page));
  return (
    <Link
      to={{ search: parameters.toString() }}
      onClick={props.onClick}
      className="rounded-md border border-slate-300 bg-white px-4 py-2 font-medium hover:bg-slate-100"
    >
      {props.children}
    </Link>
  );
}

interface Props {
  page: number;
  total: number;
  /** The links disappear while the next page is loading, so the focus needs a new place. */
  onLeave: () => void;
}

export function Pagination({ page, total, onLeave }: Props) {
  const last = Math.ceil(total / PAGE_SIZE);
  if (last <= 1) return null;
  return (
    <nav aria-label="Pages" className="mt-6 flex flex-wrap items-center gap-4">
      {page > 1 && <PageLink page={page - 1} onClick={onLeave}>Previous</PageLink>}
      <span>Page {page} of {last}</span>
      {page < last && <PageLink page={page + 1} onClick={onLeave}>Next</PageLink>}
    </nav>
  );
}
