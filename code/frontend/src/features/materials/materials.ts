import { pollIntervalMs } from "../../modelTasks";
import type { CourseCall } from "../map/course";
export const purposes = ["embedding", "explanation", "practice"] as const;
export type Purpose = (typeof purposes)[number];
export const permissionInfo = {
    embedding: { name: "语义检索", help: "将文字片段发送给向量服务，建立索引，按含义查找资料。" },
    explanation: { name: "资料问答", help: "允许问答模型使用相关片段。生成回答前还会征求本次同意。" },
    practice: { name: "个人加练", help: "申请加练时，允许出题模型使用相关片段生成练习题。" },
};
export function targetTree(catalog: Catalog) {
    const remaining = new Set(Object.keys(catalog.points));
    const point = (id: string) => ({ key: "point:" + id, label: catalog.points[id] });
    const chapters = Object.entries(catalog.chapters).map(([id, c]) => ({
        key: "chapter:" + id,
        label: c.name,
        children: c.points.filter((k) => remaining.delete(k)).map(point),
    }));
    return [...chapters, ...Array.from(remaining, point)];
}
type Association = Pick<Material, "targets" | "knowledge_id">;
export function targetNames(m: Association, catalog: Catalog) {
    const values = m.targets?.length ? m.targets : m.knowledge_id ? ["point:" + m.knowledge_id] : [];
    return values.map((value) => {
        const [type, id] = value.split(":");
        const name = type === "chapter" ? catalog.chapters[id]?.name : catalog.points[id];
        return name || value;
    });
}
export function subjectGroups(catalog: Catalog) {
    const groups = new Map<string, string[]>();
    for (const [id, c] of Object.entries(catalog.chapters)) {
        const [subject, chapter] = c.name.split(" · ");
        if (!chapter) continue;
        groups.set(subject, [...(groups.get(subject) ?? []), id]);
    }
    return groups;
}
export function matchesChapter(m: Association, id: string, catalog: Catalog) {
    if (!id) return true;
    const points = catalog.chapters[id]?.points ?? [];
    if (!m.targets?.length) return points.includes(m.knowledge_id ?? "");
    return m.targets.some((t) => t === "chapter:" + id || (t.startsWith("point:") && points.includes(t.slice(6))));
}
export interface Material {
    id: string;
    title: string;
    text: string;
    targets: string[];
    knowledge_id?: string;
    external_processing_allowed: boolean;
    embedding_allowed: boolean;
    explanation_allowed: boolean;
    practice_allowed: boolean;
    chunks: { id: string; text: string; location?: string }[];
}
export interface Catalog {
    mineru_available?: boolean;
    chapters: Record<string, { name: string; points: string[] }>;
    points: Record<string, string>;
}
export interface SourceLabel {
    title: string;
    location?: string;
}
export interface SourceHit extends SourceLabel {
    id: string;
    text: string;
    source_type: string;
    external_processing_allowed: boolean;
}
export interface Job {
    selected_sources?: SourceLabel[];
    id: string;
    kind: string;
    status: string;
    created_at?: number;
    query?: string | null;
    previous_job_id?: string | null;
    material_id?: string | null;
    knowledge_id?: string | null;
    result: unknown;
    error?: unknown;
}
export function validatePdf(file: File) {
    if (file.size > 20971520) throw new Error("PDF 不得超过 20 MiB。");
    if (!file.name.toLowerCase().endsWith(".pdf")) throw new Error("请选择 PDF 文件。");
}
export function validateImport(targets: string[], text: string, file?: File) {
    if (!targets.length) throw new Error("请手选至少一个章节或知识点。");
    if (file && text.trim()) throw new Error("文本和 PDF 需分开导入。");
    if (file) validatePdf(file);
    else if (!text.trim() || text.length > 20000) throw new Error("正文需为 1～20,000 字符。");
}
export type PdfParser = "local" | "mineru";

export async function importMaterial(
    call: CourseCall,
    input: {
        title: string;
        text: string;
        targets: string[];
        permissions: Record<Purpose, boolean>;
        file?: File;
        parser?: PdfParser;
        allowMineru?: boolean;
    },
) {
    validateImport(input.targets, input.text, input.file);
    if (!input.file)
        return call<Job>("/material-imports/selected", "POST", {
            source_type: "text",
            title: input.title,
            text: input.text,
            targets: input.targets,
            ...Object.fromEntries(Object.entries(input.permissions).map(([k, v]) => [k + "_allowed", v])),
        });
    const parser = input.parser ?? "local";
    if (parser === "mineru" && input.allowMineru !== true) throw new Error("请授权本次 PDF 在线解析。");
    const form = new FormData();
    form.append("parser", parser);
    form.append("allow_mineru", String(parser === "mineru" && input.allowMineru === true));
    form.append("file", input.file);
    form.append("title", input.title);
    input.targets.forEach((t) => form.append("targets", t));
    Object.entries(input.permissions).forEach(([key, value]) => form.append(key + "_allowed", String(value)));
    return call<Job>("/material-imports/pdf/selected", "POST", form);
}

export const statusLabels: Record<string, string> = {
    queued: "等待处理",
    running: "处理中",
    succeeded: "完成",
    failed: "失败",
    cancelled: "已取消",
};
export function jobStatus(job: Job) {
    return statusLabels[job.status] ?? job.status;
}
export function jobError(job: Job) {
    const result = job.result;
    return job.error ?? (result && typeof result === "object" && "error" in result ? result.error : undefined);
}
export function importFailure(job: Job) {
    const error = jobError(job);
    if (typeof error === "string" && error) return error;
    if (error && typeof error === "object" && "message" in error) return String(error.message);
    return job.status === "cancelled" ? "导入已取消。" : "导入失败，请检查资料后重试。";
}

export async function waitForImport(call: CourseCall, initial: Job, signal: AbortSignal) {
    let job = initial;
    const deadline = Date.now() + 120000;
    while (job.status === "queued" || job.status === "running") {
        signal.throwIfAborted();
        if (Date.now() >= deadline) throw new Error("资料仍在处理，请稍后查询进度。");
        await new Promise((resolve) => setTimeout(resolve, pollIntervalMs.materialImport));
        signal.throwIfAborted();
        job = await call<Job>("/jobs/" + encodeURIComponent(initial.id));
        if (job.id !== initial.id) throw new Error("无法确认本次导入结果，请重新查询。");
    }
    signal.throwIfAborted();
    if (!["succeeded", "failed", "cancelled"].includes(job.status)) throw new Error("导入状态未知，请重新查询。");
    return job;
}

export function citations(result: unknown): string[] {
    if (!result || typeof result !== "object") return [];
    const r = result as Record<string, unknown>;
    if (!Array.isArray(r.citations)) return [];
    const labels = new Map<string, string>();
    if (Array.isArray(r.sources))
        for (const source of r.sources) {
            if (!source?.id || !source.title) continue;
            labels.set(source.id, [source.title, source.location].filter(Boolean).join(" · "));
        }
    return r.citations.map((id) => labels.get(id) ?? String(id));
}

export function recommendedSources(hits: { id: string; external_processing_allowed: boolean }[]) {
    const allowed = hits.filter((hit) => hit.external_processing_allowed === true).map((hit) => hit.id);
    return [...new Set(allowed)].slice(0, 3);
}
