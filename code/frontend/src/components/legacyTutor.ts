import type { InjectionKey, ShallowRef } from "vue";
import type { CourseCall, CourseQuestion, CourseFeedback } from "../features/map/course";
import type { Job } from "../types";

export interface LegacyContext {
    knowledgeId: string;
    taskId: string;
    question: CourseQuestion;
    feedback?: CourseFeedback;
}
export const legacyTutor: InjectionKey<ShallowRef<LegacyContext | undefined>> = Symbol("legacyTutor");

interface Source {
    id: string;
    source_type: string;
    external_processing_allowed: boolean;
}

export async function explainLegacy(call: CourseCall, context: LegacyContext, message: string, signal: AbortSignal) {
    const { knowledgeId, question, feedback } = context;
    const path = "/retrieval/sources?knowledge_id=" + encodeURIComponent(knowledgeId);
    const { items } = await call<{ items: Source[] }>(path, "GET", undefined, signal);
    signal.throwIfAborted();
    const keys = items
        .filter((s) => s.source_type === "public" && s.external_processing_allowed === true)
        .slice(0, 3)
        .map((s) => s.id);
    if (!keys.length) throw new Error("本知识点暂无可用的公共资料。");
    const instruction = feedback ? "结合本题和作答解释思路。" : "只给思路，不透露正确选项或答案。";
    const options = question.options.map((o) => o.id + " " + o.text).join("；");
    const query = [instruction, message, question.stem, options].join("\n");
    return call<Job>(
        "/explanations",
        "POST",
        {
            knowledge_id: knowledgeId,
            source_keys: keys,
            allow_external: true,
            query: Array.from(query).slice(0, 500).join(""),
            attempt_id: feedback?.attempt_id,
        },
        signal,
    );
}
