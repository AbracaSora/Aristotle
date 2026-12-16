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

// 知识图谱与认知证据
export interface KnowledgeNode {
    id: string;
    name: string;
    prerequisites: string[];
}

export interface KnowledgeGraph {
    version: string;
    nodes: KnowledgeNode[];
}

export interface CognitiveEvidence {
    level: Level;
    count: number;
    correct_rate: number | null;
    evidence_status: "sufficient" | "insufficient";
    last_at: number | null;
}

export interface KnowledgeState {
    knowledge_id: string;
    name: string;
    status: "insufficient" | "needs_review" | "provisional";
    evidence_count: number;
    correct_rate: number | null;
    unmet_prerequisites: string[];
    cognitive: CognitiveEvidence[];
}

export interface LearningState {
    graph_version: string;
    policy_version: string;
    window_days: number;
    states: KnowledgeState[];
    notice: string;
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

// 学习资料与来源
export interface Material {
    id: string;
    title: string;
    text: string;
    knowledge_id: string;
    confirmed: boolean;
    external_processing_allowed?: boolean;
    source_location: string;
    chunks?: SourceChunk[];
}

export interface SourceChunk {
    id: string;
    text: string;
    knowledge_id: string;
    status: "pending" | "confirmed" | "rejected";
    location: string;
    implementation: string;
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
