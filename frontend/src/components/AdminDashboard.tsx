import { useCallback, useEffect, useState } from "react";
import { Activity, Cpu, FileCheck2, MessageSquare, Users } from "lucide-react";
import { api, ApiClientError } from "../api/client";
import type { AdminAnalyticsResponse } from "../types/api";

interface AdminDashboardProps {
  workspaceId: string;
}

export function AdminDashboard({ workspaceId }: AdminDashboardProps) {
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [data, setData] = useState<AdminAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAnalytics(
        workspaceId,
        startDate || undefined,
        endDate || undefined
      );
      setData(res);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to load analytics.");
    } finally {
      setLoading(false);
    }
  }, [workspaceId, startDate, endDate]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  const maxQueries = Math.max(1, ...(data?.daily_series.map((d) => d.queries) ?? [1]));

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Admin Usage Analytics</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Monitor query volume, document ingestion, token consumption, and active members.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="date"
            aria-label="Start date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900"
          />
          <input
            type="date"
            aria-label="End date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900"
          />
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
        >
          {error}
        </div>
      )}

      {loading && !data ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900">
          Loading analytics...
        </div>
      ) : (
        data && (
          <>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span>Total Queries</span>
                  <MessageSquare className="h-4 w-4 text-brand-600" />
                </div>
                <p className="mt-2 text-2xl font-bold">{data.total_queries}</p>
                <p className="mt-1 text-xs text-slate-500">
                  Avg latency: {data.avg_query_latency_ms} ms
                </p>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span>Uploads & Index</span>
                  <FileCheck2 className="h-4 w-4 text-emerald-600" />
                </div>
                <p className="mt-2 text-2xl font-bold">{data.total_uploads}</p>
                <p className="mt-1 text-xs text-slate-500">
                  Ready: {data.documents_ready} • Failed: {data.documents_failed}
                </p>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span>Total Tokens</span>
                  <Cpu className="h-4 w-4 text-purple-600" />
                </div>
                <p className="mt-2 text-2xl font-bold">{data.total_tokens.toLocaleString()}</p>
                <p className="mt-1 text-xs text-slate-500">
                  In: {data.total_prompt_tokens.toLocaleString()} • Out:{" "}
                  {data.total_completion_tokens.toLocaleString()}
                </p>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span>Active Users</span>
                  <Users className="h-4 w-4 text-amber-600" />
                </div>
                <p className="mt-2 text-2xl font-bold">{data.active_users}</p>
                <p className="mt-1 text-xs text-slate-500">Searches: {data.total_searches}</p>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold">
                <Activity className="h-4 w-4 text-brand-600" /> Daily Activity
              </h2>
              {data.daily_series.length === 0 ? (
                <p className="text-sm text-slate-500">No usage events recorded in this period.</p>
              ) : (
                <div className="space-y-2.5">
                  {data.daily_series.map((pt) => (
                    <div key={pt.day} className="flex items-center gap-3 text-xs">
                      <span className="w-24 shrink-0 text-slate-500">{pt.day}</span>
                      <div className="flex-1 rounded-full bg-slate-100 dark:bg-slate-800">
                        <div
                          className="h-2.5 rounded-full bg-brand-600"
                          style={{ width: `${Math.max(4, (pt.queries / maxQueries) * 100)}%` }}
                        />
                      </div>
                      <span className="w-36 shrink-0 text-right text-slate-600 dark:text-slate-300">
                        {pt.queries}q / {pt.uploads}u / {pt.tokens} tok
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
              <div className="border-b border-slate-200 px-5 py-3 dark:border-slate-800">
                <h2 className="text-sm font-semibold">Top Users</h2>
              </div>
              {data.top_users.length === 0 ? (
                <p className="p-5 text-sm text-slate-500">No user activity yet.</p>
              ) : (
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50 text-xs text-slate-500 dark:bg-slate-950">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">User</th>
                      <th className="px-4 py-2.5 font-medium">Queries</th>
                      <th className="px-4 py-2.5 font-medium">Uploads</th>
                      <th className="px-4 py-2.5 font-medium">Tokens</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                    {data.top_users.map((u) => (
                      <tr key={u.user_id}>
                        <td className="px-4 py-2.5">
                          <p className="font-medium">{u.full_name}</p>
                          <p className="text-xs text-slate-500">{u.email}</p>
                        </td>
                        <td className="px-4 py-2.5">{u.query_count}</td>
                        <td className="px-4 py-2.5">{u.upload_count}</td>
                        <td className="px-4 py-2.5">{u.total_tokens.toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </>
        )
      )}
    </div>
  );
}
