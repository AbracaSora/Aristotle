import type { Job, SourceLabel } from "./materials";

export interface QuestionTurn {
    id: string;
    text: string;
    scope: string;
    localKey?: string;
    noMatches?: boolean;
    sources?: SourceLabel[];
}

// 只沿明确的上一轮编号回溯，不用时间或相同知识点推断对话。
export function questionHistory(jobs: Job[], id: string) {
    const byId = new Map(jobs.map((job) => [job.id, job]));
    const seen = new Set<string>();
    const turns: QuestionTurn[] = [];
    let job = byId.get(id);
    while (job && turns.length < 50 && !seen.has(job.id)) {
        if (job.kind !== "live_explanation" || !job.query || !job.knowledge_id) break;
        seen.add(job.id);
        turns.push({ id: job.id, text: job.query, scope: job.knowledge_id, sources: job.selected_sources });
        job = byId.get(job.previous_job_id ?? "");
    }
    const partial = !!byId.get(turns[turns.length - 1]?.id)?.previous_job_id;
    return { turns: turns.reverse(), partial };
}
