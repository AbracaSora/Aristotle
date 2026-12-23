import { citations, jobError, jobStatus, type Catalog, type Job } from "./materials";

function resultOf(job: Job) {
    return job.result && typeof job.result === "object" ? (job.result as Record<string, unknown>) : {};
}

function failure(job: Job) {
    const error = jobError(job);
    if (typeof error === "string" && error) return error;
    if (error && typeof error === "object" && "message" in error) return String(error.message);
    return "任务未完成，请检查资料或稍后重试。";
}

function outcome(job: Job, result: Record<string, unknown>) {
    if (job.status === "failed") return failure(job);
    if (job.status === "queued") return "已提交，等待处理";
    if (job.status === "running") return "正在处理，结果会自动更新";
    if (job.status === "cancelled") return "任务已取消";
    if (result.source_deleted) return "资料已删除";
    if (typeof result.chunk_count === "number") return "已保存 " + result.chunk_count + " 个文字片段";
    return String(result.answer || result.explanation || result.summary || result.notice || jobStatus(job));
}

function sourceName(job: Job, catalog: Catalog) {
    const id = job.knowledge_id;
    if (!id) return "";
    return catalog.points[id] || catalog.chapters[id.replace(/^chapter:/, "")]?.name || "";
}

function indexMessage(job: Job) {
    return job.status === "failed" ? "语义检索暂不可用" : "正在准备语义检索";
}

function summary(job: Job, label: string, count: number) {
    if (job.kind === "live_index") return indexMessage(job);
    if (job.status !== "succeeded" || job.kind === "import") return label;
    if (resultOf(job).insufficient_evidence) return "资料依据不足";
    return count ? "已生成回答 · 引用 " + count + " 条来源" : "已生成回答";
}

interface Context {
    titles: Map<string, string>;
    catalog: Catalog;
}

function citedTitle(result: Record<string, unknown>) {
    if (!Array.isArray(result.sources) || !Array.isArray(result.citations)) return "";
    const [id] = result.citations;
    const first = result.sources.find((source) => id && source?.id === id);
    return typeof first?.title === "string" ? first.title : "";
}

function describe(job: Job, ctx: Context, index?: Job) {
    const result = resultOf(job);
    const refs = citations(result);
    const material = ctx.titles.get(job.material_id || String(result.material_id));
    const source = material || sourceName(job, ctx.catalog);
    const text = outcome(job, result);
    const question = job.kind === "live_explanation";
    const resume = question && !!job.query && !!job.knowledge_id;
    const title = (resume && job.query) || citedTitle(result) || source || (question ? "资料问答" : "资料处理");
    const time = index?.created_at ?? job.created_at;
    const date = time == null ? null : new Date(time * 1000);
    return {
        job,
        result,
        text,
        title,
        date,
        question,
        resume,
        updated: time ?? 0,
        status: index?.status ?? job.status,
        kind: question ? "资料问答" : job.kind === "import" ? "导入资料" : "资料处理",
        summary: summary(job, text, refs.length),
        refs: refs.length ? refs : [source || "暂无来源信息"],
        skipped: Array.isArray(result.skipped_pages) ? result.skipped_pages.join("、") : "",
        notice: typeof result.notice === "string" && result.notice !== text ? result.notice : "",
        index,
        hint: index ? indexMessage(index) : "",
        reason: index?.status === "failed" ? failure(index) : "",
    };
}

// /jobs 已按创建时间倒序。先记录最新状态，成功或取消后不再显示此前的失败。
function indexAlerts(jobs: Job[]) {
    const latest = new Map<string, Job>();
    for (const job of jobs) {
        if (job.kind !== "live_index") continue;
        const key = job.material_id || (job.knowledge_id ? "scope:" + job.knowledge_id : "job:" + job.id);
        if (!latest.has(key)) latest.set(key, job);
    }
    return new Map([...latest].filter(([, job]) => ["queued", "running", "failed"].includes(job.status)));
}

export function recordRows(jobs: Job[], ctx: Context) {
    const alerts = indexAlerts(jobs);
    const rows = [];
    for (const job of jobs) {
        if (job.kind === "live_index") continue;
        const id = job.kind === "import" ? String(resultOf(job).material_id) : "";
        const alert = alerts.get(id);
        alerts.delete(id);
        rows.push(describe(job, ctx, resultOf(job).source_deleted ? undefined : alert));
    }
    for (const alert of alerts.values()) rows.push(describe(alert, ctx));
    return rows.sort((a, b) => b.updated - a.updated);
}
