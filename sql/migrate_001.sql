-- 把舊的資料庫升級成新版目標（每週總量）。重複執行沒關係，全新的資料庫不需要跑
-- 用 EXEC 包起來，是因為 SQL Server 會先檢查整份檔案，看到還沒建立的欄位就會報錯
IF COL_LENGTH('activities', 'goal_metric') IS NULL
    ALTER TABLE activities ADD goal_metric VARCHAR(10) NULL;

EXEC('UPDATE activities SET goal_metric = ''distance'' WHERE code IN (''running'', ''walking'', ''cycling'', ''swimming'')');
EXEC('UPDATE activities SET goal_metric = ''minutes''  WHERE code IN (''jump_rope'', ''plank'')');
EXEC('UPDATE activities SET goal_metric = ''reps''     WHERE code IN (''squat'', ''lunge'', ''push_up'', ''pull_up'', ''sit_up'')');
EXEC('UPDATE activities SET goal_metric = ''volume''   WHERE code IN (''deadlift'', ''bench_press'')');
EXEC('UPDATE activities SET name_zh = N''徒手深蹲'' WHERE code = ''squat''');
EXEC('UPDATE activities SET name_zh = N''徒手弓箭步'' WHERE code = ''lunge''');

IF NOT EXISTS (SELECT 1 FROM activities WHERE code = 'weighted_squat')
    EXEC('INSERT INTO activities (code, name_zh, kind, met, supports_distance, goal_metric)
          VALUES (''weighted_squat'', N''負重深蹲'', ''strength'', 5.0, 0, ''volume'')');
IF NOT EXISTS (SELECT 1 FROM activities WHERE code = 'weighted_lunge')
    EXEC('INSERT INTO activities (code, name_zh, kind, met, supports_distance, goal_metric)
          VALUES (''weighted_lunge'', N''負重弓箭步'', ''strength'', 5.0, 0, ''volume'')');

EXEC('ALTER TABLE activities ALTER COLUMN goal_metric VARCHAR(10) NOT NULL');

IF OBJECT_ID('ck_activities_goal_metric') IS NULL
    EXEC('ALTER TABLE activities ADD CONSTRAINT ck_activities_goal_metric
          CHECK (goal_metric IN (''distance'', ''volume'', ''reps'', ''minutes''))');

-- 舊版的 goals 欄位差太多，直接整張刪掉重建
IF COL_LENGTH('goals', 'goal_type') IS NOT NULL
    DROP TABLE goals;

IF OBJECT_ID('goals') IS NULL
    EXEC('CREATE TABLE goals (
        id           INT IDENTITY PRIMARY KEY,
        user_id      INT          NOT NULL REFERENCES users(id),
        activity_id  INT          NOT NULL REFERENCES activities(id),
        metric       VARCHAR(10)  NOT NULL CHECK (metric IN (''distance'', ''volume'', ''reps'', ''minutes'')),
        target_value DECIMAL(9,1) NOT NULL CHECK (target_value > 0),
        start_week   DATE         NOT NULL,
        end_week     DATE,
        source       VARCHAR(10)  NOT NULL CHECK (source IN (''manual'', ''ai'')),
        created_at   DATETIME2    NOT NULL DEFAULT SYSUTCDATETIME(),
        CONSTRAINT ck_goals_weeks CHECK (end_week IS NULL OR end_week > start_week)
    )');

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'uq_goals_active')
    EXEC('CREATE UNIQUE INDEX uq_goals_active ON goals (user_id, activity_id) WHERE end_week IS NULL');

EXEC('SELECT code, name_zh, goal_metric FROM activities ORDER BY id');
