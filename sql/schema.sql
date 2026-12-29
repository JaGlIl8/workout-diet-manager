-- 從零開始建資料庫時用的，內容永遠是最新版。已經有資料的資料庫要用 migrate_*.sql 升級

-- 同一個人用 Google 和 Microsoft 登入會是兩個帳號
CREATE TABLE users (
    id            INT IDENTITY PRIMARY KEY,
    auth_provider NVARCHAR(20)  NOT NULL,
    auth_id       NVARCHAR(200) NOT NULL,
    display_name  NVARCHAR(100),
    timezone      NVARCHAR(50)  NOT NULL DEFAULT 'Asia/Taipei',
    ai_daily_limit INT          NOT NULL CONSTRAINT df_users_ai_daily_limit DEFAULT 0
                                CONSTRAINT ck_users_ai_daily_limit CHECK (ai_daily_limit >= 0),
    created_at    DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT uq_users_auth UNIQUE (auth_provider, auth_id)
);

-- 一個人只有一筆，所以直接用 user_id 當主鍵
CREATE TABLE user_profiles (
    user_id       INT PRIMARY KEY REFERENCES users(id),
    sex           CHAR(1)      CHECK (sex IN ('M', 'F')),
    birth_year    SMALLINT,
    height_cm     DECIMAL(4,1),
    experience    VARCHAR(10)  CHECK (experience IN ('none', 'some', 'regular')),
    objective     VARCHAR(10)  CHECK (objective IN ('lose', 'gain', 'maintain')),
    focus         VARCHAR(15)  CHECK (focus IN ('running_only', 'mixed')),
    location      VARCHAR(10)  CHECK (location IN ('home', 'gym', 'outdoor')),
    days_per_week TINYINT      CHECK (days_per_week BETWEEN 1 AND 7),
    updated_at    DATETIME2    NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE body_weights (
    id          INT IDENTITY PRIMARY KEY,
    user_id     INT          NOT NULL REFERENCES users(id),
    measured_on DATE         NOT NULL,
    weight_kg   DECIMAL(5,1) NOT NULL CHECK (weight_kg > 0),
    CONSTRAINT uq_body_weights_day UNIQUE (user_id, measured_on)
);

-- 運動種類，所有人共用。met 是運動強度，goal_metric 決定目標怎麼算
CREATE TABLE activities (
    id                INT IDENTITY PRIMARY KEY,
    code              VARCHAR(30)   NOT NULL UNIQUE,
    name_zh           NVARCHAR(50)  NOT NULL,
    kind              VARCHAR(10)   NOT NULL CHECK (kind IN ('cardio', 'strength')),
    met               DECIMAL(4,1)  NOT NULL,
    supports_distance BIT           NOT NULL DEFAULT 0,
    goal_metric       VARCHAR(10)   NOT NULL
                      CONSTRAINT ck_activities_goal_metric CHECK (goal_metric IN ('distance', 'volume', 'reps', 'minutes'))
);

-- 每週目標。start_week 和 end_week 都是週日，end_week 是 NULL 代表還在進行
-- 改目標時不會蓋掉舊的，會結束舊的再新增一筆，以前的達成率才不會變
CREATE TABLE goals (
    id           INT IDENTITY PRIMARY KEY,
    user_id      INT          NOT NULL REFERENCES users(id),
    activity_id  INT          NOT NULL REFERENCES activities(id),
    metric       VARCHAR(10)  NOT NULL CHECK (metric IN ('distance', 'volume', 'reps', 'minutes')),
    target_value DECIMAL(9,1) NOT NULL CHECK (target_value > 0),
    start_week   DATE         NOT NULL,
    end_week     DATE,
    source       VARCHAR(10)  NOT NULL CHECK (source IN ('manual', 'ai')),
    created_at   DATETIME2    NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT ck_goals_weeks CHECK (end_week IS NULL OR end_week > start_week)
);
-- 每種運動同時只能有一個進行中的目標
CREATE UNIQUE INDEX uq_goals_active ON goals (user_id, activity_id) WHERE end_week IS NULL;

-- 運動紀錄。每種運動用到的欄位不同，所以數字都可以是 NULL，由 workout_rules.py 檢查
CREATE TABLE workouts (
    id          INT IDENTITY PRIMARY KEY,
    user_id     INT          NOT NULL REFERENCES users(id),
    activity_id INT          NOT NULL REFERENCES activities(id),
    logged_on   DATE         NOT NULL,
    minutes     INT          CHECK (minutes > 0),
    distance_km DECIMAL(6,2) CHECK (distance_km > 0),
    sets        INT          CHECK (sets > 0),
    reps        INT          CHECK (reps > 0),
    weight_kg   DECIMAL(5,1) CHECK (weight_kg >= 0),
    note        NVARCHAR(200),
    created_at  DATETIME2    NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE INDEX ix_workouts_user_day ON workouts (user_id, logged_on);

-- 每週的營養目標，跟 goals 一樣用 start_week 和 end_week 保留歷史
CREATE TABLE nutrition_targets (
    id         INT IDENTITY PRIMARY KEY,
    user_id    INT          NOT NULL REFERENCES users(id),
    calories   INT          NOT NULL,
    protein_g  DECIMAL(5,1) NOT NULL,
    fat_g      DECIMAL(5,1) NOT NULL,
    carbs_g    DECIMAL(5,1) NOT NULL,
    fiber_g    DECIMAL(5,1),
    sodium_mg  INT,
    start_week DATE         NOT NULL,
    end_week   DATE,
    source     VARCHAR(10)  NOT NULL CHECK (source IN ('formula', 'manual')),
    created_at DATETIME2    NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT ck_nutrition_targets_weeks CHECK (end_week IS NULL OR end_week > start_week)
);

-- 一餐一筆，吃了哪些東西在 meal_items
CREATE TABLE meals (
    id         INT IDENTITY PRIMARY KEY,
    user_id    INT           NOT NULL REFERENCES users(id),
    eaten_on   DATE          NOT NULL,
    eaten_at   TIME(0),
    title      NVARCHAR(100),
    source     VARCHAR(10)   NOT NULL CHECK (source IN ('photo', 'label', 'manual', 'my_food')),
    created_at DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE INDEX ix_meals_user_day ON meals (user_id, eaten_on);

CREATE TABLE meal_items (
    id           INT IDENTITY PRIMARY KEY,
    meal_id      INT           NOT NULL REFERENCES meals(id) ON DELETE CASCADE,
    food_name    NVARCHAR(100) NOT NULL,
    portion_desc NVARCHAR(50),
    calories     INT,
    protein_g    DECIMAL(5,1),
    fat_g        DECIMAL(5,1),
    carbs_g      DECIMAL(5,1),
    sugar_g      DECIMAL(5,1),
    fiber_g      DECIMAL(5,1),
    sodium_mg    INT,
    confidence   VARCHAR(6)    CHECK (confidence IN ('high', 'medium', 'low'))
);
CREATE INDEX ix_meal_items_meal ON meal_items (meal_id);

-- 常吃的食物，還沒有做
CREATE TABLE my_foods (
    id           INT IDENTITY PRIMARY KEY,
    user_id      INT           NOT NULL REFERENCES users(id),
    food_name    NVARCHAR(100) NOT NULL,
    portion_desc NVARCHAR(50),
    calories     INT,
    protein_g    DECIMAL(5,1),
    fat_g        DECIMAL(5,1),
    carbs_g      DECIMAL(5,1),
    sugar_g      DECIMAL(5,1),
    fiber_g      DECIMAL(5,1),
    sodium_mg    INT,
    created_at   DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME()
);

-- 以下四張是保健食品用的，還沒有做
CREATE TABLE nutrients (
    code      VARCHAR(20)   PRIMARY KEY,
    name_zh   NVARCHAR(50)  NOT NULL,
    unit      NVARCHAR(10)  NOT NULL,
    daily_ref DECIMAL(10,3)
);

CREATE TABLE supplements (
    id         INT IDENTITY PRIMARY KEY,
    user_id    INT           NOT NULL REFERENCES users(id),
    name       NVARCHAR(100) NOT NULL,
    dose_desc  NVARCHAR(50),
    active     BIT           NOT NULL DEFAULT 1,
    created_at DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE supplement_nutrients (
    supplement_id INT           NOT NULL REFERENCES supplements(id) ON DELETE CASCADE,
    nutrient_code VARCHAR(20)   NOT NULL REFERENCES nutrients(code),
    amount        DECIMAL(10,3) NOT NULL CHECK (amount >= 0),
    PRIMARY KEY (supplement_id, nutrient_code)
);

CREATE TABLE supplement_logs (
    supplement_id INT  NOT NULL REFERENCES supplements(id) ON DELETE CASCADE,
    taken_on      DATE NOT NULL,
    PRIMARY KEY (supplement_id, taken_on)
);

-- 以下三張是 AI 教練用的，還沒有做
CREATE TABLE ai_messages (
    id         INT IDENTITY PRIMARY KEY,
    user_id    INT           NOT NULL REFERENCES users(id),
    role       VARCHAR(10)   NOT NULL CHECK (role IN ('user', 'assistant')),
    content    NVARCHAR(MAX) NOT NULL,
    created_at DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME()
);
CREATE INDEX ix_ai_messages_user_time ON ai_messages (user_id, created_at);

CREATE TABLE goal_proposals (
    id         INT IDENTITY PRIMARY KEY,
    user_id    INT           NOT NULL REFERENCES users(id),
    message_id INT           REFERENCES ai_messages(id),
    origin     VARCHAR(12)   NOT NULL CHECK (origin IN ('onboarding', 'chat')),
    payload    NVARCHAR(MAX) NOT NULL CHECK (ISJSON(payload) = 1),
    reason     NVARCHAR(MAX),
    status     VARCHAR(10)   NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'rejected')),
    created_at DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    decided_at DATETIME2
);

CREATE TABLE weekly_reviews (
    user_id    INT           NOT NULL REFERENCES users(id),
    week_start DATE          NOT NULL,
    content    NVARCHAR(MAX) NOT NULL,
    created_at DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    PRIMARY KEY (user_id, week_start)
);

-- 每人每天用了幾次 AI 辨識
CREATE TABLE ai_usage (
    user_id    INT  NOT NULL REFERENCES users(id),
    used_on    DATE NOT NULL,
    used_count INT  NOT NULL DEFAULT 0,
    CONSTRAINT pk_ai_usage PRIMARY KEY (user_id, used_on)
);
