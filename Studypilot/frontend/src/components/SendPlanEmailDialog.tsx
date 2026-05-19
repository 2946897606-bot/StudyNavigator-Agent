"use client";

import { useState, useCallback } from "react";
import { Mail } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { sendPlanEmail } from "@/lib/api";

interface Toast {
  message: string;
  variant: "success" | "error";
}

interface SendPlanEmailDialogProps {
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  onToast?: (message: string, variant: "success" | "error") => void;
  children?: React.ReactNode;
}

export function SendPlanEmailDialog({
  open: controlledOpen,
  onOpenChange: controlledOnOpenChange,
  onToast,
  children,
}: SendPlanEmailDialogProps) {
  const [internalOpen, setInternalOpen] = useState(false);
  const [emailInput, setEmailInput] = useState("");
  const [emailSending, setEmailSending] = useState(false);

  const isControlled = controlledOpen !== undefined;
  const dialogOpen = isControlled ? controlledOpen : internalOpen;
  const setDialogOpen = isControlled ? controlledOnOpenChange! : setInternalOpen;

  const showToast = useCallback(
    (message: string, variant: "success" | "error") => {
      onToast?.(message, variant);
    },
    [onToast],
  );

  const handleSend = useCallback(async () => {
    const email = emailInput.trim();
    if (!email || emailSending) return;

    setEmailSending(true);
    try {
      await sendPlanEmail({ email });
      showToast(`计划邮件已发送至 ${email}`, "success");
      setDialogOpen(false);
      setEmailInput("");
    } catch (e: unknown) {
      const errMsg = e instanceof Error ? e.message : "发送失败";
      showToast(errMsg, "error");
    } finally {
      setEmailSending(false);
    }
  }, [emailInput, emailSending, showToast, setDialogOpen]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
      {children && <DialogTrigger asChild>{children}</DialogTrigger>}
      <DialogContent className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>发送今日计划邮件</DialogTitle>
          <DialogDescription>
            AI 将根据你的作业和课程表生成学习计划，并发送到指定邮箱。
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-2">
          <Input
            type="email"
            placeholder="请输入你的邮箱地址"
            value={emailInput}
            onChange={(e) => setEmailInput(e.target.value)}
            onKeyDown={handleKeyDown}
            autoFocus
          />
        </div>
        <DialogFooter className="sm:justify-end">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setDialogOpen(false)}
          >
            取消
          </Button>
          <Button
            size="sm"
            onClick={handleSend}
            disabled={!emailInput.trim() || emailSending}
          >
            {emailSending ? "发送中..." : "发送"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
