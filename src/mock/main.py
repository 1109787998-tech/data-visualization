from datetime import date, datetime, timezone
from threading import Lock
from uuid import uuid4
import sqlite3
from fastapi import FastAPI, HTTPException
from src.mock.seed import RUNTIME_DB, PLATFORMS, COLUMNS, prepare_runtime
from src.monitoring.schemas import BusinessSnapshot

app = FastAPI(title='模拟电商业务 API')
lock = Lock()
sequence = 0
scenario = 'auto'


@app.put('/scenario/{mode}')
def change_scenario(mode: str):
    global scenario
    if mode not in {'auto', 'normal', 'abnormal'}:
        raise HTTPException(400, '无效的演示场景')
    with lock:
        scenario = mode
    return {'scenario': mode}


@app.get('/daily-metrics')
def get_daily_metrics():
    """提供30天各平台的经营数据；监管系统通过 HTTP 获取。"""
    with lock:
        prepare_runtime()
        with sqlite3.connect(RUNTIME_DB) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute(f'SELECT {COLUMNS} FROM business_metrics ORDER BY day, platform')]


@app.get('/metrics', response_model=BusinessSnapshot)
def get_metrics():
    """生成一个模拟统计窗口，并将增量写入当天各平台的数据。"""
    global sequence
    with lock:
        prepare_runtime()
        sequence += 1
        n = sequence
        bad = scenario == 'abnormal' or (scenario == 'auto' and (n - 1) % 12 >= 6)
        totals = dict(gmv=0, ad_spend=0, ad_gmv=0, visitors=0, orders=0)
        with sqlite3.connect(RUNTIME_DB) as conn:
            for i, platform in enumerate(PLATFORMS):
                visitors = 75 - i * 12 + n % 4 * 3
                orders = (1 if i == 0 else 0) if bad else (4 - i + n % 2)
                gmv = orders * (105, 120, 75)[i]
                ad_gmv = round(gmv * (.65, .48, .40)[i])
                spend = (85, 42, 20)[i] if bad else max(1, round(ad_gmv / (3.5 + n % 3 * .2)))
                values = dict(gmv=gmv, ad_spend=spend, ad_gmv=ad_gmv, visitors=visitors, orders=orders)
                conn.execute('''UPDATE business_metrics SET gmv=gmv+?, ad_spend=ad_spend+?,
                    ad_gmv=ad_gmv+?, visitors=visitors+?, orders=orders+?, refund_amount=refund_amount+?
                    WHERE day=? AND platform=?''', (gmv, spend, ad_gmv, visitors, orders, round(gmv * .05), date.today().isoformat(), platform))
                for key, value in values.items():
                    totals[key] += value
        return BusinessSnapshot(source_id=uuid4().hex, observed_at=datetime.now(timezone.utc), **totals)
