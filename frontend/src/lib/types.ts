export type TaskStatus = "todo" | "in_progress" | "completed";
export type TaskPriority = "low" | "medium" | "high";

export interface Task {
  id: string;
  title: string;
  description: string | null;
  status: TaskStatus;
  priority: TaskPriority;
  due_date: string | null;
  created_at: string;
  updated_at: string;
}

export interface TaskCreate {
  title: string;
  description?: string | null;
  status?: TaskStatus;
  priority?: TaskPriority;
  due_date?: string | null;
}

export interface TaskUpdate {
  title?: string;
  description?: string | null;
  status?: TaskStatus;
  priority?: TaskPriority;
  due_date?: string | null;
}

export interface TaskStatusUpdate {
  status: TaskStatus;
}

// ---- Plan Generation ----

export interface TaskInput {
  id: string;
  title: string;
  status: string;
  priority: string;
  due_date: string | null;
}

export interface PlanRequest {
  tasks: TaskInput[];
  preferences?: string | null;
}

export interface DailyTask {
  task_id: string;
  title: string;
  time_block: string;
  estimated_minutes: number;
}

export interface DailySchedule {
  date: string;
  tasks: DailyTask[];
}

export interface PlanResponse {
  plan: {
    plan_name?: string;
    daily_schedule?: DailySchedule[];
    summary?: string;
    [key: string]: unknown;
  };
  generated_at: string;
}

// ---- Scheduler ----

export interface TaskRisk {
  task_id: string;
  title: string;
  status: string;
  priority: string;
  due_date: string | null;
  hours_remaining: number | null;
  risk_level: string;
  risk_score: number;
  recommended_action: string;
}

export interface ReorderedTask {
  task_id: string;
  title: string;
  original_priority: string;
  recommended_priority: string;
  urgency_score: number;
  rank: number;
}

export interface ScheduleRequest {
  regenerate_plan?: boolean;
  preferences?: string | null;
}

export interface ScheduleResponse {
  analysis_time: string;
  total_tasks: number;
  risk_summary: Record<string, number>;
  overall_health: string;
  tasks: TaskRisk[];
  reordered_tasks: ReorderedTask[];
  generated_plan?: Record<string, unknown> | null;
}

// ---- Schedule & Assignment ----

export interface CourseSchedule {
  id: string;
  course_name: string;
  day_of_week: number;
  start_time: string;
  end_time: string;
  weeks: string;
  classroom: string | null;
  semester: string;
}

export interface ScheduleListResponse {
  total: number;
  schedules: CourseSchedule[];
}

export interface AssignmentInfo {
  id: string;
  course_name: string;
  title: string;
  description: string | null;
  due_date: string | null;
  source: string;
  status: string;
}

export interface AssignmentListResponse {
  total: number;
  assignments: AssignmentInfo[];
}

export interface ImportResponse {
  created: number;
  message: string;
}

// ---- Image Import ----

export interface ScheduleImportItem {
  course_name: string;
  day_of_week: number;
  start_time: string;
  end_time: string;
  weeks: string;
  classroom: string | null;
}

export interface ScheduleImageResponse {
  courses: ScheduleImportItem[];
  count: number;
}

export interface ScheduleBatchRequest {
  courses: ScheduleImportItem[];
}

export interface AssignmentImportItem {
  course_name: string;
  title: string;
  description: string | null;
  due_date: string | null;
}

export interface AssignmentImageResponse {
  assignments: AssignmentImportItem[];
  count: number;
}

export interface AssignmentBatchRequest {
  assignments: AssignmentImportItem[];
}

// ---- Agent Chat ----

export interface AgentChatResponse {
  reply: string;
  action_taken: string;
  tool_results: string[];
  memories_saved: number;
  pending_question: string;
  pending_options: string[];
  auto_fix_message: string;
  strategy_suggestion: string;
  operate_card: string;   // JSON single operate card
  operate_cards: string;  // JSON array of operate cards
}

// ---- Operate Cards (unified chat-based data management) ----

export type OperateCardType = "assignment" | "schedule" | "conflict" | "expired";

export interface OperateCard {
  type: OperateCardType;
  data: Record<string, unknown>;
  actions: string[];
}

// ---- Email ----

export interface SendPlanEmailRequest {
  email: string;
  name?: string;
}

export interface SendPlanEmailResponse {
  message: string;
  plan_name: string;
}
