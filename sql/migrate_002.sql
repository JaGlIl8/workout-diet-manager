-- 加上 AI 辨識的每日次數。重複執行沒關係，全新的資料庫不需要跑
IF COL_LENGTH('users', 'ai_daily_limit') IS NULL
    ALTER TABLE users ADD ai_daily_limit INT NOT NULL
        CONSTRAINT df_users_ai_daily_limit DEFAULT 0
        CONSTRAINT ck_users_ai_daily_limit CHECK (ai_daily_limit >= 0);

IF OBJECT_ID('ai_usage') IS NULL
    CREATE TABLE ai_usage (
        user_id    INT  NOT NULL REFERENCES users(id),
        used_on    DATE NOT NULL,
        used_count INT  NOT NULL DEFAULT 0,
        CONSTRAINT pk_ai_usage PRIMARY KEY (user_id, used_on)
    );

EXEC('SELECT id, auth_provider, display_name, ai_daily_limit FROM users ORDER BY id');
