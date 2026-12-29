import os

from fastapi import Depends, HTTPException, Request

from db import get_db


# WEBSITE_SITE_NAME 是 Azure 自己設的，本機不會有
def running_on_azure():
    return bool(os.environ.get("WEBSITE_SITE_NAME"))


# 回傳 (哪一家登入, 在那一家的編號, 顯示名稱)
def read_identity(request: Request):
    if running_on_azure():
        # 沒開 Easy Auth 的話，下面的 header 誰都可以自己塞，不能相信
        if os.environ.get("WEBSITE_AUTH_ENABLED", "").lower() != "true":
            raise HTTPException(status_code=503, detail="登入功能尚未開啟")
        auth_id = request.headers.get("X-MS-CLIENT-PRINCIPAL-ID")
        if not auth_id:
            raise HTTPException(status_code=401, detail="請先登入")
        provider = request.headers.get("X-MS-CLIENT-PRINCIPAL-IDP", "unknown")
        name = request.headers.get("X-MS-CLIENT-PRINCIPAL-NAME")
        return provider, auth_id, name

    # 本機沒有 Easy Auth，用 .env 裡設定的假身分
    dev_id = os.environ.get("DEV_AUTH_ID")
    if not dev_id:
        raise HTTPException(status_code=401, detail="本機開發請在 .env 設定 DEV_AUTH_ID")
    return "dev", dev_id, os.environ.get("DEV_NAME", "開發者")


# 每個 API 都靠這個知道是誰。回傳的 dict 就是各個 API 的 user
def current_user(request: Request, conn=Depends(get_db)):
    provider, auth_id, name = read_identity(request)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, display_name, timezone FROM users WHERE auth_provider = ? AND auth_id = ?",
        (provider, auth_id),
    )
    row = cursor.fetchone()
    # 第一次登入，直接建立帳號
    if row is None:
        cursor.execute(
            "INSERT INTO users (auth_provider, auth_id, display_name) "
            "OUTPUT INSERTED.id, INSERTED.display_name, INSERTED.timezone "
            "VALUES (?, ?, ?)",
            (provider, auth_id, name),
        )
        row = cursor.fetchone()
        conn.commit()
    # 在 Google 或 Microsoft 那邊改過名字，這裡跟著更新
    elif name and name != row[1]:
        cursor.execute("UPDATE users SET display_name = ? WHERE id = ?", (name, row[0]))
        conn.commit()
        row = (row[0], name, row[2])
    return {"id": row[0], "display_name": row[1], "timezone": row[2], "provider": provider}
