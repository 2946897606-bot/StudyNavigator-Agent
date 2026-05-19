"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, useEffect } from "react";
import { Calendar, Check, ClipboardList, Image, Pencil, Trash2, Upload } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  fetchAssignments,
  updateAssignment,
  deleteAssignment,
  updateAssignmentStatus,
} from "@/lib/api";
import type { AssignmentInfo } from "@/lib/types";
import { AssignmentImportDialog } from "@/components/assignment-import-dialog";
import { AssignmentImport } from "@/components/AssignmentImport";

const STATUS_LABELS: Record<string, string> = {
  pending: "待完成",
  completed: "已完成",
  archived: "已归档",
};

interface AssignmentForm {
  course_name: string;
  title: string;
  description: string;
  due_date: string;
}

function toDatetimeLocal(iso: string | null): string {
  if (!iso) return "";
  // Convert ISO to datetime-local format: "YYYY-MM-DDTHH:MM"
  try {
    const d = new Date(iso);
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  } catch {
    return "";
  }
}

export function AssignmentCard() {
  const queryClient = useQueryClient();
  const [importOpen, setImportOpen] = useState(false);
  const [imageImportOpen, setImageImportOpen] = useState(false);
  const [editDialogOpen, setEditDialogOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<AssignmentForm>({
    course_name: "",
    title: "",
    description: "",
    due_date: "",
  });
  const [saving, setSaving] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["assignments"],
    queryFn: fetchAssignments,
  });

  const assignments = data?.assignments ?? [];

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["assignments"] });
  };

  useEffect(() => {
    const handler = () => {
      queryClient.invalidateQueries({ queryKey: ["assignments"] });
    };
    window.addEventListener("studypilot:refresh", handler);
    return () => window.removeEventListener("studypilot:refresh", handler);
  }, [queryClient]);

  const openEdit = (a: AssignmentInfo) => {
    setEditingId(a.id);
    setForm({
      course_name: a.course_name,
      title: a.title,
      description: a.description || "",
      due_date: toDatetimeLocal(a.due_date),
    });
    setEditDialogOpen(true);
  };

  const handleSave = async () => {
    if (!editingId || !form.course_name.trim() || !form.title.trim()) return;
    setSaving(true);
    try {
      const body: Record<string, unknown> = {
        course_name: form.course_name.trim(),
        title: form.title.trim(),
        description: form.description.trim() || null,
      };
      if (form.due_date) {
        body.due_date = new Date(form.due_date).toISOString();
      } else {
        body.due_date = null;
      }
      await updateAssignment(editingId, body);
      refresh();
      setEditDialogOpen(false);
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "更新失败";
      alert(msg);
    } finally {
      setSaving(false);
    }
  };

  const handleComplete = async (id: string, title: string) => {
    try {
      await updateAssignmentStatus(id, "completed");
      refresh();
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "操作失败";
      alert(msg);
    }
  };

  const handleDelete = async (id: string, title: string) => {
    if (!confirm(`确定删除作业「${title}」？`)) return;
    try {
      await deleteAssignment(id);
      refresh();
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "删除失败";
      alert(msg);
    }
  };

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row items-center justify-between pb-2">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <ClipboardList className="size-4" />
            待交作业
            {assignments.length > 0 && (
              <Badge variant="secondary" className="text-xs">
                {assignments.length}
              </Badge>
            )}
          </CardTitle>
          <div className="flex items-center gap-1">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setImageImportOpen(true)}
            >
              <Image className="size-3.5" />
              智能导入
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setImportOpen(true)}
            >
              <Upload className="size-3.5" />
              导入作业
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {isLoading && (
            <p className="text-sm text-muted-foreground py-2">加载中...</p>
          )}
          {!isLoading && assignments.length === 0 && (
            <p className="text-sm text-muted-foreground py-2">
              暂无待交作业
            </p>
          )}
          {!isLoading &&
            assignments.map((a: AssignmentInfo) => (
              <div
                key={a.id}
                className="flex items-center justify-between py-1.5 border-b last:border-0 group"
              >
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium truncate">
                    {a.title}
                  </div>
                  <div className="text-xs text-muted-foreground">
                    {a.course_name}
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0 ml-3">
                  {a.due_date && (
                    <span className="text-xs text-muted-foreground flex items-center gap-1">
                      <Calendar className="size-3" />
                      {new Date(a.due_date).toLocaleDateString("zh-CN")}
                    </span>
                  )}
                  <Badge variant="outline" className="text-xs">
                    {STATUS_LABELS[a.status] || a.status}
                  </Badge>
                  {/* Action buttons */}
                  <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity">
                    <Button
                      variant="ghost"
                      size="icon"
                      className="size-6 text-emerald-600 hover:text-emerald-700"
                      onClick={() => handleComplete(a.id, a.title)}
                      title="标记完成"
                    >
                      <Check className="size-3" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="size-6"
                      onClick={() => openEdit(a)}
                      title="编辑"
                    >
                      <Pencil className="size-3" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="size-6 text-destructive hover:text-destructive"
                      onClick={() => handleDelete(a.id, a.title)}
                      title="删除"
                    >
                      <Trash2 className="size-3" />
                    </Button>
                  </div>
                </div>
              </div>
            ))}
        </CardContent>
      </Card>

      <AssignmentImportDialog
        open={importOpen}
        onOpenChange={setImportOpen}
      />
      <AssignmentImport
        open={imageImportOpen}
        onOpenChange={setImageImportOpen}
      />

      {/* Edit dialog */}
      <Dialog open={editDialogOpen} onOpenChange={setEditDialogOpen}>
        <DialogContent className="sm:max-w-[400px]">
          <DialogHeader>
            <DialogTitle>编辑作业</DialogTitle>
          </DialogHeader>
          <div className="grid gap-3 py-2">
            <div className="space-y-1">
              <Label className="text-xs">课程名称</Label>
              <Input
                value={form.course_name}
                onChange={(e) => setForm({ ...form, course_name: e.target.value })}
                className="h-9 text-sm"
              />
            </div>
            <div className="space-y-1">
              <Label className="text-xs">作业标题</Label>
              <Input
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                className="h-9 text-sm"
              />
            </div>
            <div className="space-y-1">
              <Label className="text-xs">描述（可选）</Label>
              <Textarea
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                className="text-sm"
                rows={2}
              />
            </div>
            <div className="space-y-1">
              <Label className="text-xs">截止时间</Label>
              <Input
                type="datetime-local"
                value={form.due_date}
                onChange={(e) => setForm({ ...form, due_date: e.target.value })}
                className="h-9 text-sm"
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" size="sm" onClick={() => setEditDialogOpen(false)}>
              取消
            </Button>
            <Button
              size="sm"
              onClick={handleSave}
              disabled={saving || !form.course_name.trim() || !form.title.trim()}
            >
              {saving ? "保存中..." : "保存"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
