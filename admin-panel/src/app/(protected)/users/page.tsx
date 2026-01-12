"use client";

import { useEffect, useState, useCallback } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api, User } from "@/lib/api";
import {
  Search,
  ChevronLeft,
  ChevronRight,
  Ban,
  UserCheck,
  RefreshCw,
} from "lucide-react";
import { format } from "date-fns";
import { ru } from "date-fns/locale";

export default function UsersPage() {
  const [users, setUsers] = useState<User[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [segment, setSegment] = useState<string>("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const limit = 20;

  const loadUsers = useCallback(async () => {
    try {
      setLoading(true);
      const data = await api.getUsers(page, limit, segment || undefined);
      setUsers(data.users);
      setTotal(data.total);
    } catch (err) {
      console.error("Failed to load users:", err);
      // Mock data for demo
      setUsers([
        {
          id: 1,
          telegram_id: 123456789,
          username: "demo_user",
          full_name: "Demo User",
          first_bot_seen: "downloader",
          created_at: new Date().toISOString(),
          last_active: new Date().toISOString(),
          is_blocked: false,
        },
      ]);
      setTotal(1);
    } finally {
      setLoading(false);
    }
  }, [page, segment]);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  const handleBlock = async (telegramId: number) => {
    try {
      await api.blockUser(telegramId);
      loadUsers();
    } catch (err) {
      console.error("Failed to block user:", err);
    }
  };

  const totalPages = Math.ceil(total / limit);

  const filteredUsers = users.filter(
    (user) =>
      !search ||
      user.username?.toLowerCase().includes(search.toLowerCase()) ||
      user.full_name?.toLowerCase().includes(search.toLowerCase()) ||
      user.telegram_id.toString().includes(search)
  );

  const getBotBadgeColor = (bot: string | null) => {
    switch (bot) {
      case "downloader":
        return "bg-violet-100 text-violet-700";
      case "converter":
        return "bg-emerald-100 text-emerald-700";
      case "compressor":
        return "bg-amber-100 text-amber-700";
      default:
        return "bg-zinc-100 text-zinc-700";
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-zinc-900">Пользователи</h1>
          <p className="text-zinc-500 mt-1">
            Всего: {total.toLocaleString()} пользователей
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={loadUsers}
          className="gap-2"
        >
          <RefreshCw className="h-4 w-4" />
          Обновить
        </Button>
      </div>

      {/* Filters */}
      <Card className="border-0 shadow-lg">
        <CardContent className="p-4">
          <div className="flex gap-4">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-zinc-400" />
              <Input
                placeholder="Поиск по username, имени или ID..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="pl-10 bg-zinc-50 border-zinc-200"
              />
            </div>
            <Select value={segment} onValueChange={setSegment}>
              <SelectTrigger className="w-48 bg-zinc-50 border-zinc-200">
                <SelectValue placeholder="Все сегменты" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="">Все сегменты</SelectItem>
                <SelectItem value="new">Новые</SelectItem>
                <SelectItem value="active">Активные</SelectItem>
                <SelectItem value="sleeping">Спящие</SelectItem>
                <SelectItem value="dead">Мёртвые</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </CardContent>
      </Card>

      {/* Table */}
      <Card className="border-0 shadow-lg">
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow className="bg-zinc-50">
                <TableHead className="font-semibold">Telegram ID</TableHead>
                <TableHead className="font-semibold">Username</TableHead>
                <TableHead className="font-semibold">Имя</TableHead>
                <TableHead className="font-semibold">Бот</TableHead>
                <TableHead className="font-semibold">Регистрация</TableHead>
                <TableHead className="font-semibold">Активность</TableHead>
                <TableHead className="font-semibold">Статус</TableHead>
                <TableHead className="font-semibold text-right">
                  Действия
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {loading ? (
                <TableRow>
                  <TableCell colSpan={8} className="text-center py-8">
                    <div className="flex justify-center">
                      <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-violet-500" />
                    </div>
                  </TableCell>
                </TableRow>
              ) : filteredUsers.length === 0 ? (
                <TableRow>
                  <TableCell
                    colSpan={8}
                    className="text-center py-8 text-zinc-500"
                  >
                    Пользователи не найдены
                  </TableCell>
                </TableRow>
              ) : (
                filteredUsers.map((user) => (
                  <TableRow key={user.id} className="hover:bg-zinc-50">
                    <TableCell className="font-mono text-sm">
                      {user.telegram_id}
                    </TableCell>
                    <TableCell>
                      {user.username ? (
                        <a
                          href={`https://t.me/${user.username}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-violet-600 hover:underline"
                        >
                          @{user.username}
                        </a>
                      ) : (
                        <span className="text-zinc-400">—</span>
                      )}
                    </TableCell>
                    <TableCell>{user.full_name || "—"}</TableCell>
                    <TableCell>
                      <Badge
                        variant="secondary"
                        className={getBotBadgeColor(user.first_bot_seen)}
                      >
                        {user.first_bot_seen || "—"}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-sm text-zinc-500">
                      {format(new Date(user.created_at), "d MMM yyyy", {
                        locale: ru,
                      })}
                    </TableCell>
                    <TableCell className="text-sm text-zinc-500">
                      {user.last_active
                        ? format(new Date(user.last_active), "d MMM, HH:mm", {
                            locale: ru,
                          })
                        : "—"}
                    </TableCell>
                    <TableCell>
                      {user.is_blocked ? (
                        <Badge variant="destructive" className="gap-1">
                          <Ban className="h-3 w-3" />
                          Blocked
                        </Badge>
                      ) : (
                        <Badge
                          variant="secondary"
                          className="bg-emerald-100 text-emerald-700 gap-1"
                        >
                          <UserCheck className="h-3 w-3" />
                          Active
                        </Badge>
                      )}
                    </TableCell>
                    <TableCell className="text-right">
                      {!user.is_blocked && (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => handleBlock(user.telegram_id)}
                          className="text-red-500 hover:text-red-700 hover:bg-red-50"
                        >
                          <Ban className="h-4 w-4" />
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </CardContent>

        {/* Pagination */}
        <div className="flex items-center justify-between px-4 py-3 border-t border-zinc-100">
          <div className="text-sm text-zinc-500">
            Страница {page} из {totalPages || 1}
          </div>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page === 1}
            >
              <ChevronLeft className="h-4 w-4" />
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              disabled={page >= totalPages}
            >
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </Card>
    </div>
  );
}

