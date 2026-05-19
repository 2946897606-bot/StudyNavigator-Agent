DAY_CN_MAP: dict[int, str] = {
    1: "周一", 2: "周二", 3: "周三", 4: "周四", 5: "周五", 6: "周六", 7: "周日",
}


def build_plan_generation_messages(
    tasks: list[dict],
    preferences: str | None = None,
    schedule: list[dict] | None = None,
    assignments: list[dict] | None = None,
) -> list[dict]:
    task_lines = []
    for t in tasks:
        parts = [f"[{t.get('priority', '?').upper()}]", f"[{t.get('status', '?')}]"]
        line = f"- {' '.join(parts)} {t['title']}"
        if t.get("due_date"):
            line += f" (截止: {t['due_date'][:10]})"
        task_lines.append(line)

    prefs_text = f"\n\n用户的额外偏好：{preferences}" if preferences else ""

    schedule_text = ""
    if schedule:
        # Group by day_of_week for readability
        day_groups: dict[int, list[dict]] = {}
        for s in schedule:
            dow = s.get("day_of_week", 0)
            if dow not in day_groups:
                day_groups[dow] = []
            day_groups[dow].append(s)

        lines = []
        for dow in sorted(day_groups.keys()):
            day_label = DAY_CN_MAP.get(dow, f"周{dow}")
            lines.append(f"  {day_label}：")
            for s in day_groups[dow]:
                name = s.get("course_name", "")
                st = str(s.get("start_time", ""))[:5]
                et = str(s.get("end_time", ""))[:5]
                weeks = s.get("weeks", "")
                room = s.get("classroom", "")
                extra = f"（第{weeks}周）" if weeks else ""
                if room:
                    extra = extra.rstrip("）") + f" · {room}）" if extra else f"（{room}）"
                lines.append(f"    {st}-{et} {name}{extra}")
        schedule_text = (
            "\n\n以下是用户本学期的完整课程安排（含起止时间），这些时间段绝对禁止安排任何学习任务：\n"
            + "\n".join(lines)
        )

    assignment_text = ""
    if assignments:
        lines = []
        for a in assignments:
            title = a.get("title", "")
            course = a.get("course_name", "")
            due = a.get("due_date", "")
            desc = a.get("description", "")
            due_text = f" — 截止：{due[:10]}" if due else ""
            desc_text = f"（{desc}）" if desc else ""
            status = a.get("status", "")
            overdue_mark = " ⚠️已过期" if status == "overdue" else ""
            lines.append(f"  - [{course}] {title}{due_text}{desc_text}{overdue_mark}")
        assignment_text = (
            "\n\n以下是用户所有未完成的作业，请优先安排临近截止的作业，过期作业必须最早安排：\n"
            + "\n".join(lines)
        )

    system_prompt = (
        "你是一个 AI 学习计划助手。请根据用户的学习任务生成结构化的每日学习计划，输出 JSON 格式。"
        "考虑任务优先级、截止日期和当前状态。为每个任务分配合理的时间块。"
        "优先安排紧急任务和截止日期临近的任务。"
        "\n\n===== 🚨 强制规则 =====\n"
        "1.【上课时间绝对不可用 — 最重要！！】在安排每天的学习任务之前，你必须先检查该天（星期几）"
        "的课程安排。用户提供的课表中列出了每一天的上课起止时间，这些时间段绝对、严格禁止安排任何学习任务。"
        "例如：如果周二 10:00-11:35 有课，那么周二任何任务的 time_block 都不得与 10:00-11:35 有任何重叠。"
        "正确的做法是在 08:00-10:00（课前）或 11:35 之后（课后）安排任务。"
        "请逐天检查：先把该天所有课程时段标记为'阻塞'，然后只在阻塞时段之外的空隙中安排任务。"
        "如果在某个上课时段安排了学习任务，该计划就完全无效！\n"
        "2.【作业优先】标有 [作业] 前缀的任务是必须完成的作业，给予最高优先级。"
        "已过期的作业必须安排在今天最早的空闲时段（避开今日课程）。\n"
        "3.【时间块合理】将学习任务安排在空闲时段内，每个任务块时长不超过 120 分钟。"
        "任务开始时间应该是课程结束时间或 08:00。不要将任务安排在课程进行的时段内。\n"
        "4.【中文输出】所有生成的计划内容（plan_name、daily_schedule 中的 task 描述、summary、motivation）必须使用简体中文。\n"
        "5.【一周限制】你只能生成为期 7 天（一周）的学习计划，不能超过 7 天。"
        "如果任务过多无法在一周内完成，请按优先级和截止日期严格筛选最重要的任务排入计划，"
        "并在 summary 中明确列出哪些任务被推迟及其原因。\n"
        "6.【日期命名】plan_name 必须使用具体日期范围命名（如'5月19日-5月25日 学习计划'），"
        "严禁使用'第X周'等相对周数。所有时间信息必须基于用户消息中提供的当前时间计算，不得编造。\n"
        "7.【空闲不足警告】如果当天空闲时间不足以安排所有紧急任务，请在 summary 中明确说明，"
        "并给出调整建议（如'建议减少X科目的复习时间'或'优先保证截止日期最早的作业'）。"
    )

    # Build day-of-week → date mapping for the next 7 days
    from datetime import datetime, timedelta
    now = datetime.now()
    today_dow = now.isoweekday()  # 1=Monday, 7=Sunday
    date_dow_lines = []
    for offset in range(7):
        d = now + timedelta(days=offset)
        dow = (today_dow + offset - 1) % 7 + 1
        day_label = DAY_CN_MAP.get(dow, f"周{dow}")
        date_dow_lines.append(f"  {d.strftime('%Y-%m-%d')} = {day_label}")
    date_dow_text = (
        "\n\n未来7天的日期与星期对应关系（安排计划时必须对照课程表检查每一天的冲突）：\n"
        + "\n".join(date_dow_lines)
    )

    user_prompt = (
        "以下是我的学习任务：\n"
        + "\n".join(task_lines)
        + prefs_text
        + schedule_text
        + assignment_text
        + date_dow_text
        + "\n\n请返回 JSON 对象，包含以下字段：\n"
        '  "plan_name": 计划名称（中文）,\n'
        '  "motivation": 简短说明（中文，80字以内）：为什么本周需要做这些任务？基于当前的作业、考试或学习进度，完成这些任务对达成总体目标有何帮助？,\n'
        '  "daily_schedule": [{"date": "YYYY-MM-DD", "tasks": [{"task_id": "...", "title": "任务描述（中文）", "time_block": "HH:MM-HH:MM", "estimated_minutes": 数字}]}],\n'
        '  "summary": 计划摘要（中文），如果任务过多需说明哪些任务被推迟，如果当天空闲时间不足需说明并建议调整'
    )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
