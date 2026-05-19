"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { MessageCircle, X, Send, Mail, Calendar, BookOpen, AlertTriangle, Clock } from "lucide-react";
import type { OperateCard } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SendPlanEmailDialog } from "@/components/SendPlanEmailDialog";
import { cn } from "@/lib/utils";
import { sendAgentMessage, updateAssignmentStatus, deleteAssignment, deleteSchedule } from "@/lib/api";

interface Message {
  role: "user" | "assistant";
  content: string;
}

interface Toast {
  message: string;
  variant: "success" | "error";
}

function renderMarkdown(text: string): string {
  // Process blockquotes before newlines so ^ matches line start
  let html = text.replace(/^> (.+)$/gm, "<blockquote>$1</blockquote>");
  html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/\*(.+?)\*/g, "<em>$1</em>");
  html = html.replace(/`(.+?)`/g, "<code>$1</code>");
  html = html.replace(/\n/g, "<br/>");
  return html;
}

export function AgentChat() {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([
    { role: "assistant", content: "🖖 舰长，我是你的学习领航员。已为你加载今日学习星图，随时可以出发。" },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [emailDialogOpen, setEmailDialogOpen] = useState(false);
  const [toast, setToast] = useState<Toast | null>(null);
  const [pendingOptions, setPendingOptions] = useState<string[]>([]);
  const [strategySuggestion, setStrategySuggestion] = useState<{
    assessment: string;
    strategies: { action: string; reason: string; expected_effect: string }[];
  } | null>(null);
  const [operateCards, setOperateCards] = useState<OperateCard[]>([]);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, pendingOptions, operateCards, scrollToBottom]);

  const showToast = useCallback((message: string, variant: "success" | "error") => {
    setToast({ message, variant });
    setTimeout(() => setToast(null), 3500);
  }, []);

  const handleSend = useCallback(async (overrideText?: string) => {
    const text = (overrideText ?? input).trim();
    if (!text || loading) return;

    const userMsg: Message = { role: "user", content: text };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setPendingOptions([]);
    setStrategySuggestion(null);
    setOperateCards([]);
    setLoading(true);

    try {
      const res = await sendAgentMessage(text);
      const reply = res.reply || "抱歉，我暂时无法回复。";
      setMessages((prev) => [...prev, { role: "assistant", content: reply }]);

      // Show auto-fix notification
      if (res.auto_fix_message) {
        showToast(res.auto_fix_message, "success");
      }

      // Show option buttons if the agent is asking a question
      if (res.pending_question && res.pending_options.length > 0) {
        setPendingOptions(res.pending_options);
      }

      // Show strategy card if agent returned strategy suggestions
      if (res.strategy_suggestion) {
        try {
          const parsed = JSON.parse(res.strategy_suggestion);
          if (parsed.strategies && parsed.strategies.length > 0) {
            setStrategySuggestion(parsed);
          }
        } catch {
          // ignore parse errors
        }
      }

      // Show operate cards if agent returned them
      const cards: OperateCard[] = [];
      if (res.operate_cards) {
        try {
          const parsed = JSON.parse(res.operate_cards);
          if (Array.isArray(parsed)) cards.push(...parsed);
        } catch { /* ignore */ }
      }
      if (res.operate_card) {
        try {
          const parsed = JSON.parse(res.operate_card);
          if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
            cards.push(parsed);
          }
        } catch { /* ignore */ }
      }
      if (cards.length > 0) setOperateCards(cards);
    } catch (e: unknown) {
      const errMsg = e instanceof Error ? e.message : "请求失败";
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `出错了：${errMsg}` },
      ]);
    } finally {
      setLoading(false);
    }
  }, [input, loading, showToast]);

  const handleOptionClick = useCallback((option: string) => {
    handleSend(option);
  }, [handleSend]);

  const handleSendQuickCommand = useCallback((command: string) => {
    setInput(command);
  }, []);

  const handleEmailSent = useCallback((email: string) => {
    setMessages((prev) => [
      ...prev,
      { role: "assistant", content: `📧 今日学习计划已发送至 **${email}**，请查收！` },
    ]);
  }, []);

  const refreshPages = useCallback(() => {
    window.dispatchEvent(new CustomEvent("studypilot:refresh"));
  }, []);

  const handleOperateCardAction = useCallback(async (card: OperateCard, action: string) => {
    const d = card.data;
    const id = (d.id as string) || "";
    const title = (d.title as string) || (d.course_name as string) || "";
    const courseName = (d.course_name as string) || "";

    // Handle simple CRUD actions with direct API for speed & reliability
    if (action === "标记完成" && id) {
      try {
        await updateAssignmentStatus(id, "completed");
        setMessages((prev) => [...prev, { role: "assistant", content: `已标记完成：${title}` }]);
        setOperateCards([]);
        refreshPages();
        return;
      } catch (e: unknown) {
        const errMsg = e instanceof Error ? e.message : "操作失败";
        setMessages((prev) => [...prev, { role: "assistant", content: `操作失败：${errMsg}` }]);
        return;
      }
    }

    if (action === "删除" && id) {
      try {
        if (card.type === "schedule") {
          await deleteSchedule(id);
        } else {
          await deleteAssignment(id);
        }
        setMessages((prev) => [...prev, { role: "assistant", content: `已删除：${courseName || title}` }]);
        setOperateCards([]);
        refreshPages();
        return;
      } catch (e: unknown) {
        const errMsg = e instanceof Error ? e.message : "删除失败";
        setMessages((prev) => [...prev, { role: "assistant", content: `删除失败：${errMsg}` }]);
        return;
      }
    }

    // Fallback: send text to agent for complex actions (edit, postpone, etc.)
    let msg = "";
    if (card.type === "assignment" || card.type === "expired") {
      if (action === "撤销完成") msg = `把${title}标记为未完成`;
      else if (action === "编辑") msg = `修改${title}作业`;
      else if (action === "延后一天") msg = `把${title}的截止日期延后一天`;
      else if (action === "归档") msg = `归档${title}作业`;
      else msg = `${action} ${title}`;
    } else if (card.type === "schedule") {
      if (action === "编辑") msg = `修改${courseName}课`;
      else msg = `${action} ${courseName}`;
    } else if (card.type === "conflict") {
      if (action === "调整时间") msg = `调整冲突课程：${courseName || title}`;
      else if (action === "忽略") msg = "";
      else msg = `${action}`;
    }

    if (msg) {
      handleSend(msg);
      // After agent handles it, refresh pages
      setTimeout(() => refreshPages(), 1500);
    }
  }, [handleSend, refreshPages]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <>
      {/* Toast notification */}
      {toast && (
        <div
          className={cn(
            "fixed top-4 left-1/2 -translate-x-1/2 z-[60] rounded-lg px-4 py-3 text-sm font-medium shadow-lg animate-in fade-in slide-in-from-top-2",
            toast.variant === "success"
              ? "bg-emerald-600 text-white"
              : "bg-destructive text-white",
          )}
        >
          {toast.message}
        </div>
      )}

      {/* Email dialog */}
      <SendPlanEmailDialog
        open={emailDialogOpen}
        onOpenChange={setEmailDialogOpen}
        onToast={showToast}
      />

      {/* Floating toggle button */}
      <button
        onClick={() => setOpen(!open)}
        className={cn(
          "fixed bottom-6 right-6 z-50 flex size-14 items-center justify-center rounded-full shadow-lg transition-all duration-200",
          open
            ? "bg-muted text-muted-foreground hover:bg-muted/80"
            : "bg-primary text-primary-foreground hover:bg-primary/90",
        )}
        aria-label={open ? "关闭聊天" : "打开学习领航员"}
      >
        {open ? <X className="size-6" /> : <MessageCircle className="size-6" />}
      </button>

      {/* Chat panel */}
      <div
        className={cn(
          "fixed bottom-24 right-6 z-50 flex w-80 flex-col rounded-xl border bg-background shadow-2xl transition-all duration-200 overflow-hidden",
          open ? "h-96 opacity-100 scale-100" : "h-0 opacity-0 scale-95 pointer-events-none",
        )}
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b px-4 py-3 shrink-0">
          <div className="flex items-center gap-2">
            <div className="size-6 rounded-full bg-primary/10 flex items-center justify-center">
              <MessageCircle className="size-3.5 text-primary" />
            </div>
            <span className="font-medium text-sm">🛸 学习领航员 · Navigator</span>
          </div>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-3 py-3 space-y-3">
          {messages.map((m, idx) => (
            <div
              key={idx}
              className={cn(
                "text-sm max-w-[85%] rounded-lg px-3 py-2",
                m.role === "user"
                  ? "ml-auto bg-primary text-primary-foreground"
                  : "bg-muted [&_strong]:font-semibold [&_blockquote]:border-l-2 [&_blockquote]:border-amber-400 [&_blockquote]:pl-2 [&_blockquote]:my-1 [&_blockquote]:text-amber-700 dark:[&_blockquote]:text-amber-400 [&_code]:bg-background [&_code]:px-1 [&_code]:rounded [&_code]:text-xs",
              )}
            >
              {m.role === "assistant" ? (
                <span dangerouslySetInnerHTML={{ __html: renderMarkdown(m.content) }} />
              ) : (
                m.content
              )}
            </div>
          ))}
          {loading && (
            <div className="flex items-center gap-2 text-sm text-muted-foreground bg-muted max-w-[85%] rounded-lg px-3 py-2">
              <div className="flex gap-1">
                <span className="size-1.5 rounded-full bg-current animate-bounce" style={{ animationDelay: "0ms" }} />
                <span className="size-1.5 rounded-full bg-current animate-bounce" style={{ animationDelay: "150ms" }} />
                <span className="size-1.5 rounded-full bg-current animate-bounce" style={{ animationDelay: "300ms" }} />
              </div>
              正在思考...
            </div>
          )}

          {/* Option buttons for agent questions */}
          {pendingOptions.length > 0 && !loading && (
            <div className="flex flex-wrap gap-1.5 bg-muted max-w-[85%] rounded-lg px-3 py-2">
              <span className="text-xs text-muted-foreground w-full mb-1">请选择：</span>
              {pendingOptions.map((opt, i) => (
                <button
                  key={i}
                  onClick={() => handleOptionClick(opt)}
                  className="rounded-full border border-primary/30 px-2.5 py-1 text-xs text-primary hover:bg-primary hover:text-primary-foreground transition-colors"
                >
                  {opt}
                </button>
              ))}
            </div>
          )}
          {/* Strategy card */}
          {strategySuggestion && !loading && (
            <div className="rounded-lg border border-amber-300 dark:border-amber-700 bg-amber-50 dark:bg-amber-950/40 px-3 py-2.5 space-y-2">
              <div className="flex items-center gap-1.5">
                <span className="text-sm">💡</span>
                <span className="text-xs font-semibold text-amber-800 dark:text-amber-300">
                  策略建议
                </span>
              </div>
              {strategySuggestion.assessment && (
                <p className="text-xs text-muted-foreground">{strategySuggestion.assessment}</p>
              )}
              {strategySuggestion.strategies.map((s, i) => (
                <div key={i} className="text-xs border-t border-amber-200 dark:border-amber-800 pt-1.5 mt-1.5 first:border-0 first:pt-0 first:mt-0">
                  <p className="font-medium text-foreground">• {s.action}</p>
                  <p className="text-muted-foreground mt-0.5">{s.reason}</p>
                </div>
              ))}
            </div>
          )}

          {/* Operate cards */}
          {operateCards.length > 0 && !loading && operateCards.map((card, idx) => {
            const d = card.data;
            if (card.type === "conflict") {
              return (
                <div key={`card-${idx}`} className="rounded-lg border border-red-300 dark:border-red-700 bg-red-50 dark:bg-red-950/30 px-3 py-2.5 space-y-2">
                  <div className="flex items-center gap-1.5">
                    <AlertTriangle className="size-3.5 text-red-600" />
                    <span className="text-xs font-semibold text-red-700 dark:text-red-400">
                      ⚠️ 时间冲突 · {d.day_label as string}
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    冲突时段：{d.overlap as string}<br />
                    {(d.course1 as Record<string,string>).course_name} vs {(d.course2 as Record<string,string>).course_name}
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {card.actions.map((act, ai) => (
                      <button
                        key={ai}
                        onClick={() => handleOperateCardAction(card, act)}
                        className="rounded-full border border-red-300 dark:border-red-600 px-2.5 py-1 text-xs text-red-700 dark:text-red-300 hover:bg-red-100 dark:hover:bg-red-900/40 transition-colors"
                      >
                        {act}
                      </button>
                    ))}
                  </div>
                </div>
              );
            }
            if (card.type === "expired") {
              const daysOverdue = typeof d.days_until_due === "number" ? Math.abs(d.days_until_due) : null;
              return (
                <div key={`card-${idx}`} className="rounded-lg border border-red-300 dark:border-red-700 bg-red-50 dark:bg-red-950/30 px-3 py-2.5 space-y-1.5">
                  <div className="flex items-center gap-1.5">
                    <Clock className="size-3.5 text-red-600" />
                    <span className="text-xs font-semibold text-red-700 dark:text-red-400">
                      🔴 已过期 · {d.course_name as string}
                    </span>
                  </div>
                  <p className="text-xs font-medium">{d.title as string}</p>
                  {daysOverdue !== null && (
                    <p className="text-xs text-red-600 dark:text-red-400">超期 {daysOverdue.toFixed(0)} 天</p>
                  )}
                  <div className="flex flex-wrap gap-1.5">
                    {card.actions.map((act, ai) => (
                      <button
                        key={ai}
                        onClick={() => handleOperateCardAction(card, act)}
                        className="rounded-full border border-red-300 dark:border-red-600 px-2.5 py-1 text-xs text-red-700 dark:text-red-300 hover:bg-red-100 dark:hover:bg-red-900/40 transition-colors"
                      >
                        {act}
                      </button>
                    ))}
                  </div>
                </div>
              );
            }
            if (card.type === "schedule") {
              return (
                <div key={`card-${idx}`} className="rounded-lg border border-blue-300 dark:border-blue-700 bg-blue-50 dark:bg-blue-950/30 px-3 py-2.5 space-y-1.5">
                  <div className="flex items-center gap-1.5">
                    <Calendar className="size-3.5 text-blue-600" />
                    <span className="text-xs font-semibold text-blue-700 dark:text-blue-400">
                      {d.day_label as string} {d.start_time as string}—{d.end_time as string}
                    </span>
                  </div>
                  <p className="text-xs font-medium">{d.course_name as string}</p>
                  <p className="text-xs text-muted-foreground">
                    第{d.weeks as string}周{d.classroom ? ` · ${d.classroom}` : ""}
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {card.actions.map((act, ai) => (
                      <button
                        key={ai}
                        onClick={() => handleOperateCardAction(card, act)}
                        className="rounded-full border border-blue-300 dark:border-blue-600 px-2.5 py-1 text-xs text-blue-700 dark:text-blue-300 hover:bg-blue-100 dark:hover:bg-blue-900/40 transition-colors"
                      >
                        {act}
                      </button>
                    ))}
                  </div>
                </div>
              );
            }
            // Default: assignment card
            const isComplete = d.status === "completed";
            const isUrgent = d.is_urgent as boolean;
            return (
              <div key={`card-${idx}`} className={cn(
                "rounded-lg border px-3 py-2.5 space-y-1.5",
                isComplete
                  ? "border-green-300 dark:border-green-700 bg-green-50 dark:bg-green-950/30"
                  : isUrgent
                    ? "border-amber-300 dark:border-amber-700 bg-amber-50 dark:bg-amber-950/30"
                    : "border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900/30",
              )}>
                <div className="flex items-center gap-1.5">
                  <BookOpen className={cn("size-3.5", isComplete ? "text-green-600" : isUrgent ? "text-amber-600" : "text-muted-foreground")} />
                  <span className={cn("text-xs font-semibold", isComplete ? "text-green-700 dark:text-green-400" : isUrgent ? "text-amber-700 dark:text-amber-400" : "")}>
                    {isComplete ? "✅" : isUrgent ? "⚡" : "📋"} {d.course_name as string} — {d.title as string}
                  </span>
                </div>
                {d.due_date && (
                  <p className="text-xs text-muted-foreground">
                    截止：{(d.due_date as string).slice(0, 10)}
                    {typeof d.days_until_due === "number" && d.days_until_due >= 0 && (
                      <span className="ml-1">（剩余 {d.days_until_due.toFixed(0)} 天）</span>
                    )}
                  </p>
                )}
                <div className="flex flex-wrap gap-1.5">
                  {card.actions.map((act, ai) => (
                    <button
                      key={ai}
                      onClick={() => handleOperateCardAction(card, act)}
                      className={cn(
                        "rounded-full border px-2.5 py-1 text-xs transition-colors",
                        isComplete
                          ? "border-green-300 dark:border-green-600 text-green-700 dark:text-green-300 hover:bg-green-100 dark:hover:bg-green-900/40"
                          : isUrgent
                            ? "border-amber-300 dark:border-amber-600 text-amber-700 dark:text-amber-300 hover:bg-amber-100 dark:hover:bg-amber-900/40"
                            : "border-gray-300 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800",
                      )}
                    >
                      {act}
                    </button>
                  ))}
                </div>
              </div>
            );
          })}
          <div ref={messagesEndRef} />
        </div>

        {/* Quick commands */}
        <div className="flex items-center gap-1.5 border-t px-3 py-1.5 shrink-0 overflow-x-auto">
          <button
            onClick={() => handleSendQuickCommand("查看课表")}
            className="flex items-center gap-1 shrink-0 rounded-full border px-2.5 py-1 text-xs text-muted-foreground hover:bg-accent hover:text-accent-foreground transition-colors"
          >
            <Calendar className="size-3" />
            查看课表
          </button>
          <button
            onClick={() => handleSendQuickCommand("查看作业")}
            className="flex items-center gap-1 shrink-0 rounded-full border px-2.5 py-1 text-xs text-muted-foreground hover:bg-accent hover:text-accent-foreground transition-colors"
          >
            <BookOpen className="size-3" />
            查看作业
          </button>
          <button
            onClick={() => handleSendQuickCommand("📧 发送今日计划到邮箱")}
            className="flex items-center gap-1 shrink-0 rounded-full border px-2.5 py-1 text-xs text-muted-foreground hover:bg-accent hover:text-accent-foreground transition-colors"
          >
            <Mail className="size-3" />
            发送计划
          </button>
          <button
            onClick={() => setEmailDialogOpen(true)}
            className="flex items-center gap-1 shrink-0 rounded-full border px-2.5 py-1 text-xs text-muted-foreground hover:bg-accent hover:text-accent-foreground transition-colors"
          >
            <Mail className="size-3" />
            输入邮箱
          </button>
        </div>

        {/* Input area */}
        <div className="flex items-center gap-2 border-t px-3 py-2 shrink-0">
          <Input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="输入消息..."
            className="h-9 text-sm"
            disabled={loading}
          />
          <Button
            size="icon"
            className="size-9 shrink-0"
            onClick={() => handleSend()}
            disabled={!input.trim() || loading}
          >
            <Send className="size-4" />
          </Button>
        </div>
      </div>
    </>
  );
}
