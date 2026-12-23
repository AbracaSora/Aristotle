export type Level = "remember" | "understand" | "apply" | "analyze" | "evaluate" | "create";

// 用户与登录
export interface User {
    id: string;
    username: string;
    role: "student" | "maintainer" | "admin";
}

export interface LoginResult {
    access_token: string;
    user: User;
    expires_at: number;
}

// 题目与作答记录
export interface Attempt {
    id: string;
    task_id: string;
    question_key: string;
    submission_id: string;
    selected: string;
    correct: boolean;
    created_at: number;
    answer: string;
    explanation: string;
    level: Level;
    question_version: number;
    content_status: string;
    replayed?: boolean;
    retirement_reason?: string | null;
}

export interface HistoryPage {
    items: (Attempt & { prompt: string })[];
    total: number;
    correct_total: number;
    limit: number;
    offset: number;
}

// 后台任务与内容反馈
export interface Job {
    created_at?: number;
    knowledge_id?: string | null;
    attempt_id?: string | null;
    can_run?: boolean;
    id: string;
    kind: string;
    status: string;
    implementation: string;
    notice: string;
    result: Record<string, any>;
}

export interface ContentReport {
    id: string;
    question_key: string;
    category: string;
    message: string;
    status: string;
    resolution: string;
}

export const levelLabels: Record<Level, string> = {
    remember: "记忆",
    understand: "理解",
    apply: "应用",
    analyze: "分析",
    evaluate: "评价",
    create: "创造",
};
