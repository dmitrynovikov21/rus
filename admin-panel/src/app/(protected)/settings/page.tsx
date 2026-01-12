"use client";

import { useEffect, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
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
import { api, AdConfig } from "@/lib/api";
import { Settings, Plus, Trash2, CheckCircle2, XCircle, RefreshCw } from "lucide-react";
import { format } from "date-fns";
import { ru } from "date-fns/locale";

export default function SettingsPage() {
  const [ads, setAds] = useState<AdConfig[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  
  // Form state
  const [botType, setBotType] = useState("all");
  const [footerText, setFooterText] = useState("");
  const [isActive, setIsActive] = useState(true);
  const [priority, setPriority] = useState("10");

  useEffect(() => {
    loadAds();
  }, []);

  const loadAds = async () => {
    try {
      setLoading(true);
      const data = await api.getAds();
      setAds(data);
    } catch (err) {
      console.error("Failed to load ads:", err);
      // Mock data
      setAds([
        {
          id: 1,
          bot_type: "all",
          footer_text: "🔥 Скачай приложение: t.me/app",
          is_active: true,
          priority: 10,
          created_at: new Date().toISOString(),
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!footerText.trim()) return;

    try {
      setSaving(true);
      await api.createAd({
        bot_type: botType,
        footer_text: footerText,
        is_active: isActive,
        priority: parseInt(priority),
      });
      
      // Reset form
      setFooterText("");
      setBotType("all");
      setIsActive(true);
      setPriority("10");
      
      // Reload ads
      loadAds();
    } catch (err) {
      console.error("Failed to create ad:", err);
      alert("Ошибка при сохранении рекламы");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-zinc-900">Настройки</h1>
          <p className="text-zinc-500 mt-1">
            Управление Footer Ads и конфигурацией
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={loadAds} className="gap-2">
          <RefreshCw className="h-4 w-4" />
          Обновить
        </Button>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Form */}
        <Card className="border-0 shadow-lg">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Plus className="h-5 w-5" />
              Добавить рекламу
            </CardTitle>
            <CardDescription>
              Текст будет добавлен к каждому отправленному файлу
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="footerText">Текст рекламы *</Label>
                <Textarea
                  id="footerText"
                  placeholder="🔥 Скачай приложение: t.me/app"
                  value={footerText}
                  onChange={(e) => setFooterText(e.target.value)}
                  rows={3}
                  className="resize-none bg-zinc-50 border-zinc-200"
                  required
                />
                <p className="text-xs text-zinc-400">
                  Используйте эмодзи и ссылки для привлечения внимания
                </p>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label>Для бота</Label>
                  <Select value={botType} onValueChange={setBotType}>
                    <SelectTrigger className="bg-zinc-50 border-zinc-200">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="all">Все боты</SelectItem>
                      <SelectItem value="downloader">Downloader</SelectItem>
                      <SelectItem value="converter">Converter</SelectItem>
                      <SelectItem value="compressor">Compressor</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label>Приоритет</Label>
                  <Input
                    type="number"
                    value={priority}
                    onChange={(e) => setPriority(e.target.value)}
                    min="1"
                    max="100"
                    className="bg-zinc-50 border-zinc-200"
                  />
                  <p className="text-xs text-zinc-400">
                    Чем выше, тем чаще показывается
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-3 p-3 bg-zinc-50 rounded-lg">
                <input
                  type="checkbox"
                  id="isActive"
                  checked={isActive}
                  onChange={(e) => setIsActive(e.target.checked)}
                  className="h-4 w-4 rounded border-zinc-300 text-violet-500 focus:ring-violet-500"
                />
                <Label htmlFor="isActive" className="cursor-pointer">
                  Активна (показывать пользователям)
                </Label>
              </div>

              <Button
                type="submit"
                className="w-full bg-gradient-to-r from-violet-500 to-purple-600 hover:from-violet-600 hover:to-purple-700"
                disabled={saving || !footerText.trim()}
              >
                {saving ? (
                  <>
                    <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2" />
                    Сохранение...
                  </>
                ) : (
                  <>
                    <Plus className="h-4 w-4 mr-2" />
                    Добавить рекламу
                  </>
                )}
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Preview */}
        <Card className="border-0 shadow-lg">
          <CardHeader>
            <CardTitle>Предпросмотр</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="rounded-2xl bg-zinc-100 p-4">
              <div className="bg-white rounded-xl p-4 shadow-sm space-y-3">
                <div className="flex items-center gap-3">
                  <div className="h-12 w-12 rounded-lg bg-zinc-200 flex items-center justify-center">
                    <span className="text-2xl">🎬</span>
                  </div>
                  <div>
                    <p className="font-medium text-sm">video.mp4</p>
                    <p className="text-xs text-zinc-500">12.5 MB</p>
                  </div>
                </div>
                <div className="border-t border-zinc-100 pt-3">
                  <p className="text-sm text-zinc-600">
                    {footerText || "Текст рекламы появится здесь..."}
                  </p>
                </div>
              </div>
            </div>

            <div className="mt-6 p-4 bg-amber-50 rounded-lg border border-amber-200">
              <h4 className="font-medium text-sm text-amber-800 mb-2">
                💡 Советы:
              </h4>
              <ul className="text-sm text-amber-700 space-y-1 list-disc list-inside">
                <li>Используйте короткие ссылки (t.me/...)</li>
                <li>Добавляйте эмодзи в начало</li>
                <li>Не более 100 символов</li>
                <li>Меняйте текст раз в неделю</li>
              </ul>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Ads Table */}
      <Card className="border-0 shadow-lg">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Settings className="h-5 w-5" />
            Активные рекламы
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow className="bg-zinc-50">
                <TableHead>Текст</TableHead>
                <TableHead>Бот</TableHead>
                <TableHead>Приоритет</TableHead>
                <TableHead>Статус</TableHead>
                <TableHead>Создана</TableHead>
                <TableHead className="text-right">Действия</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {loading ? (
                <TableRow>
                  <TableCell colSpan={6} className="text-center py-8">
                    <div className="flex justify-center">
                      <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-violet-500" />
                    </div>
                  </TableCell>
                </TableRow>
              ) : ads.length === 0 ? (
                <TableRow>
                  <TableCell
                    colSpan={6}
                    className="text-center py-8 text-zinc-500"
                  >
                    Рекламы пока нет
                  </TableCell>
                </TableRow>
              ) : (
                ads.map((ad) => (
                  <TableRow key={ad.id}>
                    <TableCell className="max-w-xs">
                      <p className="truncate">{ad.footer_text}</p>
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant="secondary"
                        className={
                          ad.bot_type === "all"
                            ? "bg-zinc-100"
                            : ad.bot_type === "downloader"
                            ? "bg-violet-100 text-violet-700"
                            : ad.bot_type === "converter"
                            ? "bg-emerald-100 text-emerald-700"
                            : "bg-amber-100 text-amber-700"
                        }
                      >
                        {ad.bot_type}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <span className="font-mono text-sm">{ad.priority}</span>
                    </TableCell>
                    <TableCell>
                      {ad.is_active ? (
                        <Badge className="bg-emerald-100 text-emerald-700 gap-1">
                          <CheckCircle2 className="h-3 w-3" />
                          Активна
                        </Badge>
                      ) : (
                        <Badge className="bg-zinc-100 text-zinc-600 gap-1">
                          <XCircle className="h-3 w-3" />
                          Отключена
                        </Badge>
                      )}
                    </TableCell>
                    <TableCell className="text-sm text-zinc-500">
                      {format(new Date(ad.created_at), "d MMM yyyy", {
                        locale: ru,
                      })}
                    </TableCell>
                    <TableCell className="text-right">
                      <Button
                        variant="ghost"
                        size="sm"
                        className="text-red-500 hover:text-red-700 hover:bg-red-50"
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}

