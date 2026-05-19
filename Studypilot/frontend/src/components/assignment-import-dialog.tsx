"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { importAssignmentExcel } from "@/lib/api";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function AssignmentImportDialog({ open, onOpenChange }: Props) {
  const queryClient = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: (f: File) => importAssignmentExcel(f),
    onSuccess: (data) => {
      setResult(data.message);
      queryClient.invalidateQueries({ queryKey: ["assignments"] });
    },
  });

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (f) {
      setFile(f);
      setResult(null);
    }
  };

  const handleUpload = () => {
    if (file) mutation.mutate(file);
  };

  const handleClose = (open: boolean) => {
    onOpenChange(open);
    if (!open) {
      setFile(null);
      setResult(null);
      mutation.reset();
    };
  };

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>导入作业</DialogTitle>
          <DialogDescription>
            上传 .xlsx 格式的作业文件，列顺序：课程名、作业标题、描述、截止时间
          </DialogDescription>
        </DialogHeader>

        <div className="grid gap-4 py-4">
          <input
            ref={fileRef}
            type="file"
            accept=".xlsx,.xls"
            onChange={handleFileChange}
            className="text-sm"
          />
          {file && (
            <p className="text-sm text-muted-foreground">
              已选择：{file.name}
            </p>
          )}
          {result && (
            <p className="text-sm text-green-600 font-medium">{result}</p>
          )}
          {mutation.isError && (
            <p className="text-sm text-destructive">
              {(mutation.error as Error).message}
            </p>
          )}
        </div>

        <DialogFooter>
          <Button
            onClick={handleUpload}
            disabled={!file || mutation.isPending}
          >
            <span className="inline-flex items-center gap-2">
              <div
                className={
                  "size-4 animate-spin rounded-full border-2 border-current border-t-transparent " +
                  (!mutation.isPending ? "hidden" : "")
                }
              />
              {mutation.isPending ? "导入中..." : "上传并导入"}
            </span>
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
