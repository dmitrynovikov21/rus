"use client";

import { useEffect, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { api, StatsSummary, UserSegment } from "@/lib/api";
import {
  Users,
  Download,
  RefreshCw,
  FileOutput,
  Activity,
  TrendingUp,
  Clock,
  Ban,
} from "lucide-react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";

// Mock chart data (в production получать с API)
const chartData = [
  { name: "Пн", users: 40, downloads: 24 },
  { name: "Вт", users: 30, downloads: 13 },
  { name: "Ср", users: 20, downloads: 98 },
  { name: "Чт", users: 27, downloads: 39 },
  { name: "Пт", users: 18, downloads: 48 },
  { name: "Сб", users: 23, downloads: 38 },
  { name: "Вс", users: 34, downloads: 43 },
];

function StatCard({
  title,
  value,
  icon: Icon,
  trend,
  color = "violet",
}: {
  title: string;
  value: string | number;
  icon: React.ElementType;
  trend?: string;
  color?: string;
}) {
  const colorClasses = {
    violet: "from-violet-500 to-purple-600",
    emerald: "from-emerald-500 to-teal-600",
    amber: "from-amber-500 to-orange-600",
    rose: "from-rose-500 to-pink-600",
  };

  return (
    <Card className="overflow-hidden border-0 shadow-lg">
      <CardContent className="p-6">
        <div className="flex items-center justify-between">
          <div>
            <p className="text-sm font-medium text-zinc-500">{title}</p>
            <p className="text-3xl font-bold text-zinc-900 mt-1">
              {typeof value === "number" ? value.toLocaleString() : value}
            </p>
            {trend && (
              <p className="text-sm text-emerald-600 mt-1 flex items-center gap-1">
                <TrendingUp className="h-3 w-3" />
                {trend}
              </p>
            )}
          </div>
          <div
            className={`flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br ${colorClasses[color as keyof typeof colorClasses]} shadow-lg`}
          >
            <Icon className="h-6 w-6 text-white" />
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

export default function DashboardPage() {
  const [stats, setStats] = useState<StatsSummary | null>(null);
  const [segments, setSegments] = useState<UserSegment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    try {
      setLoading(true);
      const [statsData, segmentsData] = await Promise.all([
        api.getStatsSummary(),
        api.getSegments(),
      ]);
      setStats(statsData);
      setSegments(segmentsData);
    } catch (err) {
      setError("Не удалось загрузить данные. Убедитесь, что Backend Core запущен.");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-violet-500" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center h-64 text-center">
        <div className="text-red-500 mb-4">{error}</div>
        <button
          onClick={loadData}
          className="px-4 py-2 bg-violet-500 text-white rounded-lg hover:bg-violet-600 transition-colors"
        >
          Повторить
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-zinc-900">Dashboard</h1>
          <p className="text-zinc-500 mt-1">Обзор статистики экосистемы</p>
        </div>
        <button
          onClick={loadData}
          className="flex items-center gap-2 px-4 py-2 text-sm text-zinc-600 hover:text-zinc-900 transition-colors"
        >
          <RefreshCw className="h-4 w-4" />
          Обновить
        </button>
      </div>

      {/* Stats Grid */}
      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">
        <StatCard
          title="Всего пользователей"
          value={stats?.total_users || 0}
          icon={Users}
          trend="+12% за неделю"
          color="violet"
        />
        <StatCard
          title="Активных (24ч)"
          value={stats?.active_24h || 0}
          icon={Activity}
          color="emerald"
        />
        <StatCard
          title="Скачиваний"
          value={stats?.total_downloads || 0}
          icon={Download}
          color="amber"
        />
        <StatCard
          title="Заблокировано"
          value={stats?.blocked_users || 0}
          icon={Ban}
          color="rose"
        />
      </div>

      {/* Charts and Segments */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Chart */}
        <Card className="lg:col-span-2 border-0 shadow-lg">
          <CardHeader>
            <CardTitle className="text-lg font-semibold">
              Активность за неделю
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e4e4e7" />
                  <XAxis dataKey="name" stroke="#71717a" fontSize={12} />
                  <YAxis stroke="#71717a" fontSize={12} />
                  <Tooltip
                    contentStyle={{
                      background: "white",
                      border: "none",
                      borderRadius: "12px",
                      boxShadow: "0 10px 40px rgba(0,0,0,0.1)",
                    }}
                  />
                  <Line
                    type="monotone"
                    dataKey="users"
                    stroke="#8b5cf6"
                    strokeWidth={2}
                    dot={false}
                    name="Пользователи"
                  />
                  <Line
                    type="monotone"
                    dataKey="downloads"
                    stroke="#10b981"
                    strokeWidth={2}
                    dot={false}
                    name="Скачивания"
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        {/* Segments */}
        <Card className="border-0 shadow-lg">
          <CardHeader>
            <CardTitle className="text-lg font-semibold">
              Сегменты пользователей
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-4">
              {segments.map((segment) => (
                <div
                  key={segment.segment}
                  className="flex items-center justify-between p-3 rounded-lg bg-zinc-50"
                >
                  <div className="flex items-center gap-3">
                    <Badge
                      variant="secondary"
                      className={
                        segment.segment === "active"
                          ? "bg-emerald-100 text-emerald-700"
                          : segment.segment === "new"
                          ? "bg-violet-100 text-violet-700"
                          : segment.segment === "sleeping"
                          ? "bg-amber-100 text-amber-700"
                          : "bg-zinc-200 text-zinc-600"
                      }
                    >
                      {segment.segment}
                    </Badge>
                  </div>
                  <span className="font-semibold text-zinc-900">
                    {segment.count.toLocaleString()}
                  </span>
                </div>
              ))}
              
              {segments.length === 0 && (
                <div className="text-center text-zinc-500 py-4">
                  Нет данных
                </div>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Bottom Stats */}
      <div className="grid gap-6 md:grid-cols-3">
        <StatCard
          title="Конвертаций"
          value={stats?.total_conversions || 0}
          icon={FileOutput}
          color="violet"
        />
        <StatCard
          title="Сжатий"
          value={stats?.total_compressions || 0}
          icon={RefreshCw}
          color="emerald"
        />
        <StatCard
          title="Активных (7д)"
          value={stats?.active_7d || 0}
          icon={Clock}
          color="amber"
        />
      </div>
    </div>
  );
}

