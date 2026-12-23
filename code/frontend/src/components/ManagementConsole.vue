<script setup lang="ts">
    import { computed, onMounted, ref } from "vue";
    import { NButton, NInput, NSelect, NAlert, NTag, NInputNumber, NPopconfirm } from "naive-ui";
    import { levelLabels, type User, type Job, type Level } from "../types";
    import CurriculumPublisher from "./CurriculumPublisher.vue";
    import ModelPolicyLimits, { type PolicyLimits } from "./ModelPolicyLimits.vue";
    import ManualCandidate from "./ManualCandidate.vue";
    import CandidateReview from "./CandidateReview.vue";

    const props = defineProps<{
        user: User;
        call: <T>(path: string, method?: string, body?: unknown) => Promise<T>;
    }>();

    // 题目与候选审核
    const questions = ref<any[]>([]);
    const candidates = ref<any[]>([]);
    const reports = ref<any[]>([]);
    const reviewableCandidates = computed(() => {
        const pendingKeys = new Set(questions.value.filter((q) => q.status === "pending_review").map((q) => q.key));
        return candidates.value.filter(
            (candidate) => candidate.decision === "pending" && pendingKeys.has(candidate.question_key),
        );
    });

    // 后台任务与审计
    const jobs = ref<Job[]>([]);
    const audit = ref<any[]>([]);
    const users = ref<User[]>([]);
    const busy = ref(false);

    // 模型场景与操作反馈
    const selected = ref("");
    const scenario = ref("normal");
    const simulatedLevel = ref<Level>("understand");
    const reason = ref("");
    const result = ref<Job | null>(null);
    const notice = ref("");

    // 题目录入与图谱编辑
    const draft = ref(
        JSON.stringify(
            {
                question_id: "example_stack",
                version: 1,
                knowledge_id: "stack",
                prompt: "入栈 A、B 后弹出一次，栈顶是什么？",
                options: ["A", "B"],
                answer: "A",
                explanation: "B 后进入先弹出，留下 A。",
                source: "人工编写样例，审核前不得用于学习",
            },
            null,
            2,
        ),
    );
    const graphJSON = ref("");

    // 模型配置与调用记录
    const settings = ref<any>(null);
    const policies = ref<PolicyLimits>({});
    const activeLimits = ref<{
        timeout_seconds: number;
        retries: number;
        total_budget_seconds: number;
        daily_annotation_limit: number;
    } | null>(null);
    const modelStatus = ref<any>(null);
    const modelCalls = ref<any[]>([]);

    interface ProviderSnapshot {
        settings: Record<string, unknown> & { mode: string };
        active_limits: typeof activeLimits.value;
        policy_limits?: PolicyLimits;
        generation: { models: string[]; model: string | null; configured: boolean; error?: string };
    }
    const generation = ref<ProviderSnapshot["generation"] | null>(null);

    function showSettings(snapshot: ProviderSnapshot) {
        settings.value = {
            generation_model: null,
            ...snapshot.settings,
            mode: snapshot.settings.mode === "disabled" ? "disabled" : "live",
        };
        generation.value = snapshot.generation;
        modelStatus.value = {
            ...modelStatus.value,
            generation: snapshot.generation,
            enabled: snapshot.settings.mode !== "disabled",
        };
        activeLimits.value = snapshot.active_limits;
        policies.value = snapshot.policy_limits ?? {};
    }

    async function saveSettings() {
        const { revision, ...body } = settings.value;
        showSettings(await props.call<ProviderSnapshot>("/admin/provider-settings", "PATCH", body));
        notice.value = "配置版本已保存并记录审计";
    }

    // 控制台数据加载
    async function reload() {
        const [j, a, live] = await Promise.all([
            props.call<{ items: Job[] }>("/admin/jobs"),
            props.call<{ items: any[] }>("/admin/audit"),
            props.call<any>("/model-status"),
        ]);
        jobs.value = j.items;
        audit.value = a.items;
        modelStatus.value = live;
        if (props.user.role === "maintainer") {
            const [q, c, r] = await Promise.all([
                props.call<{ items: any[] }>("/admin/questions"),
                props.call<{ items: any[] }>("/admin/candidates"),
                props.call<{ items: any[] }>("/admin/content-reports"),
            ]);
            questions.value = q.items;
            candidates.value = c.items;
            reports.value = r.items;
        } else {
            const [s, u] = await Promise.all([
                props.call<ProviderSnapshot>("/admin/provider-settings"),
                props.call<{ items: User[] }>("/admin/users"),
            ]);
            showSettings(s);
            users.value = u.items;
            modelCalls.value = (await props.call<{ items: any[] }>("/admin/model-calls")).items;
        }
    }

    async function run(fn: () => Promise<void>, refresh = true) {
        if (busy.value) return;
        busy.value = true;
        notice.value = "";
        try {
            await fn();
            if (refresh) await reload();
        } catch (e) {
            const message = e instanceof Error ? e.message : "操作失败";
            notice.value = notice.value ? notice.value + "。刷新工作台失败：" + message : message;
        } finally {
            busy.value = false;
        }
    }

    // 题目版本与上下架
    function revision(q: any) {
        draft.value = JSON.stringify(
            {
                question_id: q.question_id,
                version: q.version + 1,
                knowledge_id: q.knowledge_id,
                prompt: q.prompt,
                options: q.options,
                answer: q.answer,
                explanation: q.explanation,
                source: q.source,
            },
            null,
            2,
        );
        notice.value = "已载入修订草稿，请修改正文后建立新版本。旧版本及历史作答保留。";
    }

    async function create() {
        await run(async () => {
            const q = await props.call<any>("/admin/questions", "POST", JSON.parse(draft.value));
            selected.value = q.key;
            notice.value = "草稿已建立，尚不可分配给学生。";
        });
    }

    async function retire(key: string) {
        await run(async () => {
            await props.call(`/admin/questions/${encodeURIComponent(key)}/retire`, "POST");
            const question = questions.value.find((item) => item.key === key);
            if (question) question.status = "retired";
            if (selected.value === key) selected.value = "";
            notice.value = `已停用题目版本 ${key}。`;
        });
    }

    // 候选标注与审核
    async function annotate() {
        await run(async () => {
            result.value = await props.call<Job>(`/admin/questions/${selected.value}/annotation-jobs`, "POST", {
                scenario: scenario.value,
                suggested_level: simulatedLevel.value,
            });
        });
    }

    async function review(id: string, body: { decision: string }) {
        await run(async () => {
            await props.call(`/admin/candidates/${id}/review`, "POST", body);
            notice.value = body.decision === "approve" ? "已发布审核通过的题目版本。" : "已驳回候选。";
        });
    }

    // 内容反馈处理
    async function resolve(r: any, action: string) {
        await run(async () => {
            await props.call(`/admin/content-reports/${r.id}/resolve`, "POST", {
                action,
                reason: reason.value,
            });
        });
    }

    onMounted(() => run(reload, false));
</script>
<template>
    <div class="section-heading">
        <div>
            <span class="eyebrow">CONTENT & OPERATIONS</span>
            <h1>{{ user.role === "admin" ? "系统管理" : "内容维护与审核" }}</h1>
        </div>
        <NButton :loading="busy" @click="run(reload, false)">刷新工作台</NButton>
    </div>
    <NAlert type="info" class="notice"
        >认知标注可明确选择真实模型或故障模拟。草稿 → 候选 → 人工核验答案、解析和标签 →
        发布。模型不能自行发布内容。</NAlert
    >
    <section class="panel" v-if="modelStatus">
        <h3>模型连接状态</h3>
        <p>
            生成：{{ modelStatus.generation.configured ? modelStatus.generation.model : "尚未配置" }} · Embedding：{{
                modelStatus.embedding.configured ? modelStatus.embedding.model : "尚未配置"
            }}
            · {{ modelStatus.enabled ? "允许显式调用" : "管理员已禁用" }}
        </p>
        <p class="muted">管理员可以切换生成模型。服务地址、密钥和向量模型由后端配置。</p>
        <details v-if="user.role === 'admin'">
            <summary>模型调用记录（不含问题或私人正文）</summary>
            <p v-for="c in modelCalls" :key="c.id">
                {{ c.purpose }} · {{ c.model }} · {{ c.status }} · 实际请求 {{ c.external_calls }} ·
                {{ c.usage?.total_tokens ?? "未知" }} tokens · {{ c.error_code }}
            </p>
        </details>
    </section>
    <NAlert v-if="notice" type="info" class="notice">{{ notice }}</NAlert>
    <template v-if="user.role === 'maintainer'">
        <section class="panel">
            <h2>1. 建立题目版本</h2>
            <p class="muted">完整题干、选项、答案、解析和来源一起送审。已发布版本不能原地修改。</p>
            <NInput v-model:value="draft" type="textarea" :rows="10" aria-label="题目草稿 JSON" /><NButton
                type="primary"
                :loading="busy"
                @click="create"
                >建立草稿版本</NButton
            >
            <details class="history-details">
                <summary>题目版本 · {{ questions.length }} 项</summary>
                <article v-for="q in questions" :key="q.key" class="source-chunk">
                    <NTag>{{ q.status }}</NTag> {{ q.key }} · {{ q.prompt }}
                    <p>答案 {{ q.answer }} · {{ q.explanation }}</p>
                    <NButton size="small" :disabled="busy" @click="revision(q)">以此建立修订草稿</NButton>
                    <NPopconfirm v-if="q.status !== 'retired'" @positive-click="retire(q.key)">
                        <template #trigger><NButton size="small" :disabled="busy">停用版本</NButton></template>
                        确认停用 {{ q.key }}？
                    </NPopconfirm>
                    <ManualCandidate
                        v-if="['draft', 'pending_review'].includes(q.status)"
                        :question="q"
                        :call="call"
                        :disabled="busy"
                        @saved="run(reload, false)"
                    />
                </article>
            </details>
        </section>
        <section class="panel">
            <h2>2. 模型候选与标注验证</h2>
            <div class="scope-bar">
                <NSelect
                    aria-label="待标注题目"
                    v-model:value="selected"
                    placeholder="选择草稿/待审核版本"
                    :options="
                        questions
                            .filter((q) => ['draft', 'pending_review'].includes(q.status))
                            .map((q) => ({ label: q.key + ' · ' + q.prompt, value: q.key }))
                    "
                /><NSelect
                    aria-label="模拟候选标签"
                    v-model:value="simulatedLevel"
                    :options="Object.entries(levelLabels).map(([value, label]) => ({ value, label }))"
                /><NSelect
                    aria-label="标注模拟情形"
                    v-model:value="scenario"
                    :options="[
                        { label: '正常（低置信度候选）', value: 'normal' },
                        { label: '超时', value: 'timeout' },
                        { label: '限流', value: 'rate_limited' },
                        { label: '输出结构错误', value: 'invalid_output' },
                        { label: '题目版本过期', value: 'stale_version' },
                    ]"
                />
            </div>
            <NButton :loading="busy" :disabled="!selected" @click="annotate">建立 mock 标注任务</NButton>
            <NButton
                type="primary"
                :disabled="busy || !selected || !modelStatus?.generation.configured || !modelStatus?.enabled"
                @click="
                    run(async () => {
                        result = await call<Job>(`/admin/questions/${selected}/model-annotations`, 'POST');
                    })
                "
                >请求真实模型标注</NButton
            >
            <div v-if="result" class="flow-focus">
                <NTag>{{ result.status }}</NTag>
                <p>{{ result.result.error || result.notice }}</p>
                <NButton
                    v-if="result.status === 'queued'"
                    :loading="busy"
                    @click="
                        run(async () => {
                            result = await call<Job>(
                                result!.kind.startsWith('live_')
                                    ? `/model-jobs/${result!.id}/dispatch`
                                    : `/jobs/${result!.id}/run`,
                                'POST',
                            );
                        })
                    "
                    >{{ result.kind.startsWith("live_") ? "启动后台处理" : "运行 mock 标注" }}</NButton><NButton
                    v-if="result.result.retryable"
                    :loading="busy"
                    @click="
                        run(async () => {
                            result = await call<Job>(
                                result!.kind.startsWith('live_')
                                    ? `/model-jobs/${result!.id}/retry`
                                    : `/jobs/${result!.id}/retry`,
                                'POST',
                            );
                        })
                    "
                    >重试（计入配额）</NButton
                >
                <NButton
                    text
                    @click="
                        run(async () => {
                            result = await call<Job>(`/jobs/${result!.id}`);
                        })
                    "
                    >刷新任务与候选</NButton
                >
                <pre>{{ JSON.stringify(result.result, null, 2) }}</pre>
            </div>
        </section>
        <section class="panel">
            <h2>3. 人工审核与问题处理</h2>
            <CandidateReview
                v-for="c in reviewableCandidates"
                :key="c.id"
                :candidate="c"
                :question="questions.find((q) => q.key === c.question_key)"
                :busy="busy"
                @review="review(c.id, $event)"
            />
            <details class="history-details">
                <summary>已审核标注与修订记录</summary>
                <article
                    v-for="c in candidates.filter((c) => c.decision !== 'pending')"
                    :key="c.id"
                    class="source-chunk"
                >
                    <strong>{{ c.question_key }} · {{ c.decision === "approve" ? "批准" : "驳回" }}</strong>
                    <p>
                        候选：{{ c.candidate.primary_level }}；最终：{{ c.review?.final_level || "无" }} ·
                        {{ c.provider }} · {{ c.rule_version }}
                    </p>
                    <p>{{ c.review?.reason }}</p>
                </article>
            </details>
            <h3>学习者上报</h3>
            <label v-if="reports.some((r) => r.status === 'open')" class="field"
                >处理理由<NInput v-model:value="reason" type="textarea"
            /></label>
            <p v-if="!reports.length" class="muted">暂无问题报告。</p>
            <article v-for="r in reports" :key="r.id" class="source-chunk">
                <NTag>{{ r.status }}</NTag>
                <p>{{ r.question_key }} · {{ r.category }} · {{ r.message }}</p>
                <p>{{ r.resolution }}</p>
                <div v-if="r.status === 'open'" class="actions">
                    <NButton :disabled="busy || !reason.trim()" @click="resolve(r, 'retire')"
                        >停用版本并记录原因</NButton
                    ><NButton :disabled="busy || !reason.trim()" @click="resolve(r, 'resolve')">记录处理结论</NButton
                    ><NButton text :disabled="busy || !reason.trim()" @click="resolve(r, 'dismiss')">驳回报告</NButton>
                </div>
            </article>
        </section>
        <CurriculumPublisher :call="call" />
        <details class="panel">
            <summary>维护旧版独立知识图</summary>
            <p class="muted">
                提交 version 和
                nodes（id/name/prerequisites）。先修成环、引用不存在及删除仍被内容引用的知识点均会被拒绝。
            </p>
            <NInput
                v-model:value="graphJSON"
                type="textarea"
                :rows="6"
                placeholder='{"version":"graph-v2","nodes":[...]}'
            /><NButton
                :disabled="busy || !graphJSON.trim()"
                @click="
                    run(async () => {
                        await call('/admin/graphs', 'POST', JSON.parse(graphJSON));
                        notice = '知识图已发布';
                    })
                "
                >发布知识图版本</NButton
            >
        </details>
    </template>
    <template v-else-if="settings">
        <section class="panel">
            <h2>模型调用设置</h2>
            <template v-if="generation">
                <p>生成模型 · 当前配置为 {{ generation.model || "未选择" }}</p>
                <NSelect
                    data-testid="generation-model"
                    v-model:value="settings.generation_model"
                    :options="generation.models.map((model) => ({ label: model, value: model }))"
                    :disabled="busy || !generation.models.length"
                    clearable
                    placeholder="跟随后端默认模型"
                />
                <p class="muted">
                    保存后，答疑、提示、加练、变式订正、小测、考后反馈、学习报告、资料解释和认知标注共用所选模型。清空选择并保存可恢复默认。
                </p>
                <NAlert v-if="!generation.configured" type="warning">
                    {{ generation.error || "生成服务尚未就绪，请检查后端的模型、服务地址和密钥配置。" }}
                </NAlert>
            </template>
            <NSelect
                v-model:value="settings.mode"
                :options="[
                    { label: '允许已配置的模型服务', value: 'live' },
                    { label: '禁用模型（学习继续使用已发布内容）', value: 'disabled' },
                ]"
            />
            <h3>普通交互 · 提示、评语、资料解释与标注</h3>
            <p class="muted">
                任务总时限包含排队与重试。仅在服务明确限流时按设置重试，超时或断线后不会自动再次生成。修改在保存后生效。
            </p>
            <NAlert type="warning" v-if="!policies.interactive">未取得服务端时限，请检查模型配置。</NAlert>
            <div class="settings-grid">
                <label
                    >单次超时（秒）<NInputNumber
                        v-model:value="settings.timeout_seconds"
                        :min="1"
                        :max="policies.interactive?.max_timeout"
                        :disabled="!policies.interactive" /></label
                ><label>重试次数<NInputNumber v-model:value="settings.retries" :min="0" :max="1" /></label
                ><label
                    >任务总时限（秒）<NInputNumber
                        v-model:value="settings.total_budget_seconds"
                        :min="1"
                        :max="policies.interactive?.max_budget"
                        :disabled="!policies.interactive" /></label
                ><label
                    >每日标注请求额度（北京时间）<NInputNumber
                        v-model:value="settings.daily_annotation_limit"
                        :min="1"
                        :max="200"
                /></label>
            </div>
            <p v-if="activeLimits">
                当前调用限制：单次 {{ activeLimits.timeout_seconds }} 秒，最多重试 {{ activeLimits.retries }} 次，
                任务总时限 {{ activeLimits.total_budget_seconds }} 秒，每日标注额度
                {{ activeLimits.daily_annotation_limit }}。
            </p>
            <ModelPolicyLimits v-model="settings" :limits="policies" :disabled="busy" />
            <p>
                最近 {{ modelCalls.length }} 条模型记录共发出
                {{ modelCalls.reduce((sum, c) => sum + c.external_calls, 0) }} 次外部请求。
            </p>
            <div class="actions">
                <NButton type="primary" :loading="busy" @click="run(saveSettings)">保存配置</NButton>
            </div>
        </section>
        <section class="panel">
            <h2>角色分配</h2>
            <p class="muted">角色变更后立即撤销该用户旧会话。内容审核使用 editor，系统配置使用 admin。</p>
            <div v-for="u in users" :key="u.id" class="scope-bar">
                <span>{{ u.username }}</span><NSelect
                    :value="u.role"
                    :disabled="busy || u.id === user.id"
                    :options="[
                        { label: '学生', value: 'student' },
                        { label: '内容维护者', value: 'maintainer' },
                        { label: '系统管理员', value: 'admin' },
                    ]"
                    @update:value="
                        (role) =>
                            run(async () => {
                                await call(`/admin/users/${u.id}/role`, 'PATCH', { role });
                            })
                    "
                />
            </div>
        </section>
    </template>
    <section class="panel">
        <h2>后台任务与失败记录</h2>
        <p v-if="!jobs.length" class="muted">暂无任务。</p>
        <article v-for="j in jobs.slice(0, 20)" :key="j.id" class="source-chunk">
            <NTag :type="j.status === 'failed' ? 'warning' : 'default'">{{ j.status }}</NTag>
            {{ j.id }}
            <NButton
                v-if="user.role === 'maintainer' && j.can_run && ['queued', 'failed'].includes(j.status)"
                text
                @click="result = j"
                >查看 / 继续任务（上方标注区）</NButton
            >
            <p>
                {{ j.result.error || (j.result.requires_review ? "候选已生成；审核结论见候选及题目记录" : j.status) }}
            </p>
            <p class="muted">
                {{ j.result.model || (j.implementation === "mock" ? "模拟任务" : j.implementation) }} ·
                {{ j.result.prompt_version }} · {{ j.result.rule_version }} · 真实调用
                {{ j.result.external_calls ?? j.result.real_external_calls ?? "未记录" }}
            </p>
        </article>
    </section>
    <details class="panel">
        <summary>配置、角色与内容审计 · 最近 {{ audit.length }} 条</summary>
        <p v-for="a in audit" :key="a.id" class="muted">
            {{ new Date(a.at * 1000).toLocaleString("zh-CN") }} · {{ a.actor_id }} · {{ a.action }} · {{ a.target }}
        </p>
    </details>
</template>
