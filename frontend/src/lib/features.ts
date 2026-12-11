import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";

export const featureQuery = ["release-features"] as const;
export type ReleaseFeatures = Readonly<Record<string, boolean>>;
export const campusFeatures = ["free_after_class", "campus_events", "study_buddy"] as const;
export const conversationFeatures = ["games", "pass_the_aux", "date_planning"] as const;
const unavailable: ReleaseFeatures = {};

export function useFeatureConfiguration() {
  const token = useAuthStore((state) => state.accessToken);
  return useQuery({
    queryKey: featureQuery,
    queryFn: () => apiFetch<ReleaseFeatures>("/api/v1/features", { cache: "no-store" }),
    enabled: Boolean(token),
    refetchInterval: 30_000,
  });
}

export function useFeatures() {
  return useFeatureConfiguration().data ?? unavailable;
}
