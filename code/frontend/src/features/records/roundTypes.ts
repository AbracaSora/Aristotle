export interface RoundQuestionData {
    question_key: string;
    prompt: string;
    correct: boolean;
    hinted: boolean;
    selected_option_id?: string;
    selected_text?: string;
    answer?: { option_id: string };
    options: { id: string; text: string }[];
    explanation: string;
    variants: RoundQuestionData[];
    task_id?: string;
    practice_id?: string;
}
export interface Round {
    id: string;
    knowledge_name: string;
    source: string;
    passed?: boolean;
    submitted_at: number;
    total: number;
    correct: number;
    questions?: RoundQuestionData[];
    corrections: {
        independent_correct: number;
        corrected: number;
        required: number;
        hint_supplemented: number;
        optional_hint_total: number;
    };
}
