"""教学用的分组规则。输入为已经提取的任务列表。"""


def by_owner(tasks):
    groups = {}
    for task in tasks:
        owner = task.get("owner") or "待认领"
        entry = (task["title"], task.get("due") or "待确认")
        groups.setdefault(owner, []).append(entry)
    return groups
