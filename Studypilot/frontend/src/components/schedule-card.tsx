"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, useEffect } from "react";
import { BookOpen, Clock, Image, MapPin, Pencil, Trash2, Upload } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { fetchSchedules, updateSchedule, deleteSchedule } from "@/lib/api";
import type { CourseSchedule } from "@/lib/types";
import { ScheduleImportDialog } from "@/components/schedule-import-dialog";
import { ScheduleImport } from "@/components/ScheduleImport";

const DAY_LABELS: Record<number, string> = {
  1: "周一", 2: "周二", 3: "周三", 4: "周四", 5: "周五", 6: "周六", 7: "周日",
};

function getTodayDow(): number {
  const d = new Date().getDay();
  return d === 0 ? 7 : d;
}

interface ScheduleForm {
  course_name: string;
  day_of_week: number;
  start_time: string;
  end_time: string;
  weeks: string;
  classroom: string;
}

export function ScheduleCard() {
  const queryClient = useQueryClient();
  const [importOpen, setImportOpen] = useState(false);
  const [imageImportOpen, setImageImportOpen] = useState(false);
  const [editDialogOpen, setEditDialogOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<ScheduleForm>({
    course_name: "",
    day_of_week: 1,
    start_time: "08:00",
    end_time: "09:40",
    weeks: "1-16",
    classroom: "",
  });
  const [saving, setSaving] = useState(false);
  const today = getTodayDow();

  const { data, isLoading } = useQuery({
    queryKey: ["schedules"],
    queryFn: fetchSchedules,
  });

  const schedules = data?.schedules ?? [];
  const todayCourses = schedules.filter(
    (s: CourseSchedule) => s.day_of_week === today,
  );

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["schedules"] });
  };

  useEffect(() => {
    const handler = () => {
      queryClient.invalidateQueries({ queryKey: ["schedules"] });
    };
    window.addEventListener("studypilot:refresh", handler);
    return () => window.removeEventListener("studypilot:refresh", handler);
  }, [queryClient]);

  const openEdit = (course: CourseSchedule) => {
    setEditingId(course.id);
    setForm({
      course_name: course.course_name,
      day_of_week: course.day_of_week,
      start_time: course.start_time.slice(0, 5),
      end_time: course.end_time.slice(0, 5),
      weeks: course.weeks,
      classroom: course.classroom || "",
    });
    setEditDialogOpen(true);
  };

  const handleSave = async () => {
    if (!editingId || !form.course_name.trim()) return;
    setSaving(true);
    try {
      await updateSchedule(editingId, {
        course_name: form.course_name.trim(),
        day_of_week: form.day_of_week,
        start_time: form.start_time + ":00",
        end_time: form.end_time + ":00",
        weeks: form.weeks.trim() || "1-16",
        classroom: form.classroom.trim() || null,
      });
      refresh();
      setEditDialogOpen(false);
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : "更新失败";
      alert(msg);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: string, name: string) => {
    if (!confirm(`确定删除课程「${name}」？`)) return;
    try {
      await deleteSchedule(id);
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
            <BookOpen className="size-4" />
            今日课表 · {DAY_LABELS[today]}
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
              导入课表
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {isLoading && (
            <p className="text-sm text-muted-foreground py-2">加载中...</p>
          )}
          {!isLoading && todayCourses.length === 0 && (
            <p className="text-sm text-muted-foreground py-2">
              今天没有课程安排
            </p>
          )}
          {!isLoading &&
            todayCourses.map((course: CourseSchedule) => (
              <div
                key={course.id}
                className="flex items-center justify-between py-1.5 border-b last:border-0 group"
              >
                <div className="flex items-center gap-2 min-w-0 flex-1">
                  <span className="text-sm font-medium truncate">
                    {course.course_name}
                  </span>
                </div>
                <div className="flex items-center gap-3 text-xs text-muted-foreground shrink-0">
                  <span className="flex items-center gap-1">
                    <Clock className="size-3" />
                    {course.start_time.slice(0, 5)}-{course.end_time.slice(0, 5)}
                  </span>
                  {course.classroom && (
                    <span className="flex items-center gap-1">
                      <MapPin className="size-3" />
                      {course.classroom}
                    </span>
                  )}
                  {/* Action buttons */}
                  <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity">
                    <Button
                      variant="ghost"
                      size="icon"
                      className="size-6"
                      onClick={() => openEdit(course)}
                      title="编辑"
                    >
                      <Pencil className="size-3" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="size-6 text-destructive hover:text-destructive"
                      onClick={() => handleDelete(course.id, course.course_name)}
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

      {/* Import dialogs */}
      <ScheduleImportDialog
        open={importOpen}
        onOpenChange={setImportOpen}
      />
      <ScheduleImport
        open={imageImportOpen}
        onOpenChange={setImageImportOpen}
      />

      {/* Edit dialog */}
      <Dialog open={editDialogOpen} onOpenChange={setEditDialogOpen}>
        <DialogContent className="sm:max-w-[400px]">
          <DialogHeader>
            <DialogTitle>编辑课程</DialogTitle>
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
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label className="text-xs">星期</Label>
                <Select
                  value={String(form.day_of_week)}
                  onValueChange={(v) => setForm({ ...form, day_of_week: Number(v) })}
                >
                  <SelectTrigger className="h-9 text-sm">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {Object.entries(DAY_LABELS).map(([k, v]) => (
                      <SelectItem key={k} value={k}>{v}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1">
                <Label className="text-xs">周次</Label>
                <Input
                  value={form.weeks}
                  onChange={(e) => setForm({ ...form, weeks: e.target.value })}
                  className="h-9 text-sm"
                  placeholder="1-16"
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label className="text-xs">开始时间</Label>
                <Input
                  type="time"
                  value={form.start_time}
                  onChange={(e) => setForm({ ...form, start_time: e.target.value })}
                  className="h-9 text-sm"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-xs">结束时间</Label>
                <Input
                  type="time"
                  value={form.end_time}
                  onChange={(e) => setForm({ ...form, end_time: e.target.value })}
                  className="h-9 text-sm"
                />
              </div>
            </div>
            <div className="space-y-1">
              <Label className="text-xs">教室（可选）</Label>
              <Input
                value={form.classroom}
                onChange={(e) => setForm({ ...form, classroom: e.target.value })}
                className="h-9 text-sm"
                placeholder="如：教学楼301"
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" size="sm" onClick={() => setEditDialogOpen(false)}>
              取消
            </Button>
            <Button size="sm" onClick={handleSave} disabled={saving || !form.course_name.trim()}>
              {saving ? "保存中..." : "保存"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
