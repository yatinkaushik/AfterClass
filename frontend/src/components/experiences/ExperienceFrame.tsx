import type { ReactNode } from "react";
import { ArrowLeft, Disc3 } from "lucide-react";
import { Link } from "react-router-dom";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import type { MatchItem } from "@/types/api";
import "@/styles/experiences.css";

export function ExperienceFrame({ title, intro, children, icon = <Disc3 size={29} aria-hidden="true" /> }: {
  title: string; intro: string; children: ReactNode; icon?: ReactNode;
}) {
  return <div className="experience-shell">
    <Link className="experience-link" to="/discover"><ArrowLeft size={16} aria-hidden="true" /> Discover</Link>
    <header className="experience-hero">
      <div className="experience-icon">{icon}</div>
      <div><h1>{title}</h1><p>{intro}</p></div>
    </header>
    {children}
  </div>;
}

export function useExperienceMatches(match?: number) {
  const pageSize = 60;
  const list = useInfiniteQuery({
    queryKey: ["experiences", "matches"], initialPageParam: 0, gcTime: 0,
    queryFn: ({ signal, pageParam }) => apiFetch<MatchItem[]>("/api/v1/matches?limit=" + pageSize +
      (pageParam ? "&before_id=" + pageParam : ""), { signal }),
    getNextPageParam: page => page.length === pageSize ? Math.min(...page.map(item => item.id)) : undefined,
  });
  const rows = list.data?.pages.flat();
  const direct = useQuery({ queryKey: ["experiences", "match", match], gcTime: 0, retry: false,
    enabled: !!match && !!rows && !rows.some(item => item.id === match),
    queryFn: ({ signal }) => apiFetch<MatchItem>("/api/v1/matches/" + match + "/summary", { signal }),
  });
  return {
    ...list,
    data: rows && direct.data && !rows.some(item => item.id === direct.data?.id) ? [direct.data, ...rows] : rows,
    isPending: list.isPending || direct.isLoading,
    isSuccess: list.isSuccess && !direct.isLoading,
  };
}

export function MatchPicker({ match, setMatch, data }: { match?: number; setMatch: (match?: number) => void;
  data: ReturnType<typeof useExperienceMatches> }) {
  return <section className="experience-card">
    {data.isPending && <p role="status">Loading conversations…</p>}
    {data.isError && <button className="interaction-button" onClick={() => void data.refetch()}>Retry loading conversations</button>}
    {data.isSuccess && data.data?.length === 0 && <p>Your romantic matches will appear here.</p>}
    {data.data && data.data.length > 0 && <label className="experience-fields">Conversation
      <select value={match ?? ""} onChange={event => setMatch(Number(event.target.value) || undefined)}>
        <option value="">Choose a match</option>
        {data.data.map(item => <option key={item.id} value={item.id}>{item.other_user.display_name}</option>)}
      </select>
    </label>}
    {data.hasNextPage && <button className="interaction-button" disabled={data.isFetchingNextPage}
      onClick={() => void data.fetchNextPage()}>{data.isFetchingNextPage ? "Loading conversations…" : "Load earlier conversations"}</button>}
  </section>;
}
