"""用 GitHub GraphQL 返回的逐日贡献次数生成英文、中文两份日历图。"""

from calendar import month_abbr
from datetime import date, timedelta
import json
from pathlib import Path
from string import Template
import subprocess
import sys


QUERY = """
query Activity($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""
TEMPLATE = Template(Path(__file__).with_name("activity.svg").read_text(encoding="utf-8"))


def fetch_days(login):
    """通过工作流的仓库令牌查询用户贡献日历，只读取日期和次数。"""
    response = subprocess.check_output(
        ["gh", "api", "graphql", "-f", f"query={QUERY}", "-f", f"login={login}"],
        text=True,
    )
    calendar = json.loads(response)["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = [
        (date.fromisoformat(day["date"]), day["contributionCount"])
        for week in calendar["weeks"]
        for day in week["contributionDays"]
    ]
    if sum(count for _, count in days) != calendar["totalContributions"]:
        raise ValueError("每日贡献数之和与 GitHub 返回的总数不一致")
    return days


def render(days, chinese):
    # 周日为第一行。年初、年末的不足一周按真实日期留空。
    start, end = days[0][0], days[-1][0]
    origin = start - timedelta(days=start.isoweekday() % 7)
    columns = (end - origin).days // 7 + 1
    step = 821 / columns
    cells = []
    months = []
    for index, (day, count) in enumerate(days):
        if day != start + timedelta(days=index) or count < 0:
            raise ValueError(f"贡献日历的日期或计数异常 {day}")
        col, row = divmod((day - origin).days, 7)
        x = 62 + col * step
        y = 78 + row * 15.5
        # 优先标记完整月份，首尾不足一月的部分留出文字间距。
        if (day.day == 1 or (index == 0 and day.day <= 8)) and col < columns - 1:
            label = f"{day.month}月" if chinese else month_abbr[day.month]
            kind = "quarter" if day.month in (1, 4, 7, 10) else "month"
            months.append(f'<text class="{kind}" x="{x:.1f}" y="65">{label}</text>')
        cells.append(
            f'<rect x="{x:.1f}" y="{y:g}" class="d{min(count, 4)}">'
            f'<title>{day.isoformat()} · {count}</title></rect>'
        )

    total = sum(count for _, count in days)
    active = sum(count > 0 for _, count in days)
    if chinese:
        title = f"近一年共 {total} 次贡献"
        period = f"{start:%Y.%m.%d} – {end:%Y.%m.%d}"
        summary = f"{active} 个活跃日"
        weekdays = ["周一", "周三", "周五"]
    else:
        title = f"{total} contribution{'s' if total != 1 else ''} in the last year"
        period = f"{start:%d %b %Y} – {end:%d %b %Y}"
        summary = f"{active} active day{'s' if active != 1 else ''}"
        weekdays = ["Mon", "Wed", "Fri"]

    return TEMPLATE.substitute(
        title=title, period=period, summary=summary,
        mon=weekdays[0], wed=weekdays[1], fri=weekdays[2],
        months="\n".join(months), cells="\n".join(cells),
    )


if __name__ == "__main__":
    data = fetch_days(sys.argv[1])
    for name, chinese in [("activity.svg", False), ("activity.zh-CN.svg", True)]:
        Path(name).write_text(render(data, chinese), encoding="utf-8")
