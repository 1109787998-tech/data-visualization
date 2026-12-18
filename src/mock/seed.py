"""生成可提交的虚构经营数据；运行时使用独立副本，避免修改 Git 文件。"""
import random
import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / 'data'
SEED_DB = DATA_DIR / 'business.db'
RUNTIME_DB = DATA_DIR / 'business-runtime.db'
PLATFORMS = ('抖音', '淘宝', '拼多多')
COLUMNS = 'day, platform, gmv, ad_spend, ad_gmv, visitors, orders, refund_amount'


def generate_seed(path=SEED_DB, today=None):
    """生成30天 × 3平台；固定随机种子方便复现。金额单位：元。"""
    today = today or date.today()
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)
    with sqlite3.connect(path) as conn:
        conn.execute('DROP TABLE IF EXISTS business_metrics')
        conn.execute('''CREATE TABLE business_metrics (
            day TEXT, platform TEXT, gmv INTEGER, ad_spend INTEGER,
            ad_gmv INTEGER, visitors INTEGER, orders INTEGER, refund_amount INTEGER,
            PRIMARY KEY(day, platform)) WITHOUT ROWID''')
        for offset in range(29, -1, -1):
            day = today - timedelta(days=offset)
            for platform, baseline, price, ratio in zip(PLATFORMS, (15000, 9000, 7000), (105, 120, 75), (0.65, 0.48, 0.40)):
                visitors = round(baseline * rng.uniform(.85, 1.15) * (1.15 if day.weekday() >= 5 else 1) * (.65 if offset == 0 else 1))
                orders = round(visitors * rng.uniform(.035, .055))
                gmv = orders * price
                ad_gmv = round(gmv * ratio)
                spend = round(ad_gmv / rng.uniform(3.1, 4.5))
                refunds = round(gmv * rng.uniform(.035, .075))
                conn.execute('INSERT INTO business_metrics VALUES (?,?,?,?,?,?,?,?)', (day.isoformat(), platform, gmv, spend, ad_gmv, visitors, orders, refunds))


def prepare_runtime(path=RUNTIME_DB, today=None):
    """首次启动复制种子，日期对齐今天；跨天重置演示数据。"""
    today = today or date.today()
    if path.exists():
        with sqlite3.connect(path) as conn:
            if conn.execute('SELECT max(day) FROM business_metrics').fetchone()[0] == today.isoformat():
                return
    if not SEED_DB.exists():
        generate_seed()
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SEED_DB, path)
    with sqlite3.connect(path) as conn:
        last = date.fromisoformat(conn.execute('SELECT max(day) FROM business_metrics').fetchone()[0])
        shift = (today - last).days
        # 先移出原日期范围，避免主键冲突，再移到目标日期。
        conn.execute("UPDATE business_metrics SET day=date(day, '-100000 days')")
        conn.execute("UPDATE business_metrics SET day=date(day, ?) ", (f'{100000 + shift:+d} days',))


if __name__ == '__main__':
    generate_seed()
