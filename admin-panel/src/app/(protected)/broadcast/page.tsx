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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, Broadcast } from "@/lib/api";
import { Send, Clock, CheckCircle2, XCircle, Eye, Bot } from "lucide-react";
import { format } from "date-fns";
import { ru } from "date-fns/locale";

export default function BroadcastPage() {
  const [broadcasts, setBroadcasts] = useState<Broadcast[]>([]);
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);
  
  // Form state
  const [text, setText] = useState("");
  const [buttonText, setButtonText] = useState("");
  const [buttonUrl, setButtonUrl] = useState("");
  const [targetSegment, setTargetSegment] = useState("all");
  const [targetBot, setTargetBot] = useState("all");

  useEffect(() => {
    loadBroadcasts();
  }, []);

  const loadBroadcasts = async () => {
    try {
      setLoading(true);
      const data = await api.getBroadcasts();
      setBroadcasts(data);
    } catch (err) {
      console.error("Failed to load broadcasts:", err);
      // Mock data
      setBroadcasts([
        {
          id: 1,
          text: "🎉 Новая функция уже доступна!",
          button_text: "Попробовать",
          button_url: "https://t.me/bot",
          target_segment: "active",
          target_bot: "downloader",
          status: "completed",
          total_sent: 1234,
          total_failed: 12,
          created_at: new Date().toISOString(),
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;

    try {
      setSending(true);
      await api.createBroadcast({
        text,
        button_text: buttonText || undefined,
        button_url: buttonUrl || undefined,
        target_segment: targetSegment,
        target_bot: targetBot === "all" ? undefined : targetBot,
      });
      
      // Reset form
      setText("");
      setButtonText("");
      setButtonUrl("");
      setTargetSegment("all");
      setTargetBot("all");
      
      // Reload broadcasts
      loadBroadcasts();
    } catch (err) {
      console.error("Failed to create broadcast:", err);
      alert("Ошибка при создании рассылки");
    } finally {
      setSending(false);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "completed":
        return (
          <Badge className="bg-emerald-100 text-emerald-700 gap-1">
            <CheckCircle2 className="h-3 w-3" />
            Завершено
          </Badge>
        );
      case "pending":
        return (
          <Badge className="bg-amber-100 text-amber-700 gap-1">
            <Clock className="h-3 w-3" />
            Ожидание
          </Badge>
        );
      case "sending":
        return (
          <Badge className="bg-violet-100 text-violet-700 gap-1">
            <Send className="h-3 w-3" />
            Отправка
          </Badge>
        );
      case "failed":
        return (
          <Badge className="bg-red-100 text-red-700 gap-1">
            <XCircle className="h-3 w-3" />
            Ошибка
          </Badge>
        );
      default:
        return <Badge variant="secondary">{status}</Badge>;
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-3xl font-bold text-zinc-900">Рассылки</h1>
        <p className="text-zinc-500 mt-1">
          Отправка сообщений пользователям по сегментам
        </p>
      </div>

      <Tabs defaultValue="create" className="space-y-6">
        <TabsList className="bg-zinc-100">
          <TabsTrigger value="create">Создать рассылку</TabsTrigger>
          <TabsTrigger value="history">История</TabsTrigger>
        </TabsList>

        {/* Create Tab */}
        <TabsContent value="create">
          <div className="grid gap-6 lg:grid-cols-2">
            {/* Form */}
            <Card className="border-0 shadow-lg">
              <CardHeader>
                <CardTitle>Новая рассылка</CardTitle>
                <CardDescription>
                  Заполните форму для отправки сообщения
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleSubmit} className="space-y-4">
                  <div className="space-y-2">
                    <Label htmlFor="text">Текст сообщения *</Label>
                    <Textarea
                      id="text"
                      placeholder="Введите текст рассылки..."
                      value={text}
                      onChange={(e) => setText(e.target.value)}
                      rows={5}
                      className="resize-none bg-zinc-50 border-zinc-200"
                      required
                    />
                    <p className="text-xs text-zinc-400">
                      Поддерживается HTML: &lt;b&gt;, &lt;i&gt;, &lt;a&gt;
                    </p>
                  </div>

                  <div className="grid gap-4 sm:grid-cols-2">
                    <div className="space-y-2">
                      <Label htmlFor="buttonText">Текст кнопки</Label>
                      <Input
                        id="buttonText"
                        placeholder="Открыть"
                        value={buttonText}
                        onChange={(e) => setButtonText(e.target.value)}
                        className="bg-zinc-50 border-zinc-200"
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="buttonUrl">URL кнопки</Label>
                      <Input
                        id="buttonUrl"
                        placeholder="https://t.me/..."
                        value={buttonUrl}
                        onChange={(e) => setButtonUrl(e.target.value)}
                        className="bg-zinc-50 border-zinc-200"
                      />
                    </div>
                  </div>

                  <div className="grid gap-4 sm:grid-cols-2">
                    <div className="space-y-2">
                      <Label>Сегмент</Label>
                      <Select value={targetSegment} onValueChange={setTargetSegment}>
                        <SelectTrigger className="bg-zinc-50 border-zinc-200">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="all">Все пользователи</SelectItem>
                          <SelectItem value="new">Новые (7 дней)</SelectItem>
                          <SelectItem value="active">Активные</SelectItem>
                          <SelectItem value="sleeping">Спящие</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="space-y-2">
                      <Label>Бот</Label>
                      <Select value={targetBot} onValueChange={setTargetBot}>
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
                  </div>

                  <Button
                    type="submit"
                    className="w-full bg-gradient-to-r from-violet-500 to-purple-600 hover:from-violet-600 hover:to-purple-700"
                    disabled={sending || !text.trim()}
                  >
                    {sending ? (
                      <>
                        <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2" />
                        Отправка...
                      </>
                    ) : (
                      <>
                        <Send className="h-4 w-4 mr-2" />
                        Отправить рассылку
                      </>
                    )}
                  </Button>
                </form>
              </CardContent>
            </Card>

            {/* Preview */}
            <Card className="border-0 shadow-lg">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Eye className="h-5 w-5" />
                  Предпросмотр
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="rounded-2xl bg-zinc-100 p-4 max-w-sm mx-auto">
                  {/* Message bubble */}
                  <div className="bg-white rounded-2xl rounded-tl-sm p-4 shadow-sm">
                    <div className="flex items-center gap-2 mb-2">
                      <div className="h-8 w-8 rounded-full bg-gradient-to-br from-violet-500 to-purple-600 flex items-center justify-center">
                        <Bot className="h-4 w-4 text-white" />
                      </div>
                      <span className="font-medium text-sm">Bot</span>
                    </div>
                    <div className="text-sm whitespace-pre-wrap">
                      {text || "Текст сообщения появится здесь..."}
                    </div>
                    <p className="text-xs text-zinc-400 mt-2">
                      💡 HTML теги будут работать в Telegram
                    </p>
                    {buttonText && buttonUrl && (
                      <div className="mt-3">
                        <a
                          href={buttonUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="block w-full py-2 px-4 bg-violet-500 text-white text-center rounded-lg text-sm font-medium hover:bg-violet-600 transition-colors"
                        >
                          {buttonText}
                        </a>
                      </div>
                    )}
                  </div>
                  <div className="text-xs text-zinc-400 text-right mt-2">
                    {format(new Date(), "HH:mm")}
                  </div>
                </div>

                <div className="mt-6 p-4 bg-zinc-50 rounded-lg">
                  <h4 className="font-medium text-sm mb-2">Параметры:</h4>
                  <div className="space-y-1 text-sm text-zinc-600">
                    <p>
                      Сегмент:{" "}
                      <span className="font-medium">
                        {targetSegment === "all"
                          ? "Все"
                          : targetSegment === "new"
                          ? "Новые"
                          : targetSegment === "active"
                          ? "Активные"
                          : "Спящие"}
                      </span>
                    </p>
                    <p>
                      Бот:{" "}
                      <span className="font-medium">
                        {targetBot === "all" ? "Все боты" : targetBot}
                      </span>
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {/* History Tab */}
        <TabsContent value="history">
          <Card className="border-0 shadow-lg">
            <CardHeader>
              <CardTitle>История рассылок</CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              <Table>
                <TableHeader>
                  <TableRow className="bg-zinc-50">
                    <TableHead>Текст</TableHead>
                    <TableHead>Сегмент</TableHead>
                    <TableHead>Бот</TableHead>
                    <TableHead>Статус</TableHead>
                    <TableHead>Отправлено</TableHead>
                    <TableHead>Ошибок</TableHead>
                    <TableHead>Дата</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {loading ? (
                    <TableRow>
                      <TableCell colSpan={7} className="text-center py-8">
                        <div className="flex justify-center">
                          <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-violet-500" />
                        </div>
                      </TableCell>
                    </TableRow>
                  ) : broadcasts.length === 0 ? (
                    <TableRow>
                      <TableCell
                        colSpan={7}
                        className="text-center py-8 text-zinc-500"
                      >
                        Рассылок пока нет
                      </TableCell>
                    </TableRow>
                  ) : (
                    broadcasts.map((broadcast) => (
                      <TableRow key={broadcast.id}>
                        <TableCell className="max-w-xs truncate">
                          {broadcast.text}
                        </TableCell>
                        <TableCell>
                          <Badge variant="secondary">
                            {broadcast.target_segment}
                          </Badge>
                        </TableCell>
                        <TableCell>
                          <Badge variant="outline">
                            {broadcast.target_bot || "all"}
                          </Badge>
                        </TableCell>
                        <TableCell>{getStatusBadge(broadcast.status)}</TableCell>
                        <TableCell className="text-emerald-600 font-medium">
                          {broadcast.total_sent.toLocaleString()}
                        </TableCell>
                        <TableCell className="text-red-500">
                          {broadcast.total_failed}
                        </TableCell>
                        <TableCell className="text-sm text-zinc-500">
                          {format(
                            new Date(broadcast.created_at),
                            "d MMM, HH:mm",
                            { locale: ru }
                          )}
                        </TableCell>
                      </TableRow>
                    ))
                  )}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}

