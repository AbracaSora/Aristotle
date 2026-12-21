<script setup lang="ts">
    import type { Round, RoundQuestionData } from "./features/records/roundTypes";
    import { defineAsyncComponent, onMounted, ref, shallowRef, watch } from "vue";
    import { NConfigProvider, NDropdown, NButton, NAlert, NSelect, NModal, NInput, zhCN } from "naive-ui";
    import { ArrowDown, ArrowLeft, Layers, LogOut, RefreshCw, PanelLeftOpen, PanelLeftClose } from "lucide-vue-next";
    import LoginPanel from "./components/LoginPanel.vue";
    import { useLearning } from "./useLearning";
    import { changeView } from "./features/map/viewChange";
    import type { Lesson } from "./features/map/journey";
    import "./features/map/student.css";
    import "./features/records/history.css";

    import type { ContentReport } from "./types";

    // 按页面加载组件
    const HistoryStats = defineAsyncComponent(() => import("./features/records/HistoryStats.vue"));
    const HistoryList = defineAsyncComponent(() => import("./features/records/HistoryList.vue"));
    const CurriculumMap = defineAsyncComponent(() => import("./features/map/CurriculumMap.vue"));
    const MaterialsWorkspace = defineAsyncComponent(() => import("./features/materials/MaterialsWorkspace.vue"));
    const LearningRecords = defineAsyncComponent(() => import("./features/records/LearningRecords.vue"));
    const TutorPanel = defineAsyncComponent(() => import("./components/TutorPanel.vue"));
    const LessonSpace = defineAsyncComponent(() => import("./features/map/LessonSpace.vue"));
    const ManagementConsole = defineAsyncComponent(() => import("./components/ManagementConsole.vue"));

    // 界面主题
    const theme = {
        common: {
            primaryColor: "#208064",
            primaryColorHover: "#176b53",
            primaryColorPressed: "#125640",
            successColor: "#208064",
            borderRadius: "9px",
        },
    };

    // 学习状态与请求
    const learning = useLearning();
    const { user, state, history, error, busy, mutating } = learning;
    const flowLoading = ref(false);

    async function runAction(action: () => Promise<void>) {
        if (flowLoading.value) return;
        const account = user.value;
        flowLoading.value = true;
        try {
            await action();
        } catch (reason) {
            if (user.value === account) learning.reportError(reason);
        } finally {
            if (user.value === account) flowLoading.value = false;
        }
    }

    async function refreshAll() {
        await learning.refresh();
        if (user.value?.role === "student") await runAction(loadReports);
    }

    // 学习记录页内导航
    const counts = ref({ total: 0, attempt_count: 0 });
    const recordRefresh = ref(0);
    function showAttempts() {
        const header = document.getElementById(
            !counts.value.total && history.value.total ? "legacy-heading" : "rounds-heading",
        );
        header?.focus({ preventScroll: true });
        header?.scrollIntoView({ block: "start" });
    }
    async function reloadRecords() {
        await refreshAll();
        recordRefresh.value++;
    }
    const reportOrigin = ref<{ final_test_id?: string; practice_sheet_id?: string }>({});
    function reportRound({ round, question }: { round: Round; question: RoundQuestionData }) {
        const id = round.id.slice(round.id.indexOf(":") + 1);
        const practice = question.practice_id || (round.id.startsWith("practice:") ? id : undefined);
        openReport(question.question_key);
        reportOrigin.value = practice
            ? { practice_sheet_id: practice }
            : round.id.startsWith("final:")
              ? { final_test_id: id }
              : {};
    }

    // 内容反馈
    const reports = ref<ContentReport[]>([]);
    const reportKey = ref("");
    const reportCategory = ref("answer");
    const reportText = ref("");

    async function loadReports() {
        const account = user.value;
        const result = await learning.call<{ items: ContentReport[] }>("/content-reports");
        if (user.value === account) reports.value = result.items;
    }

    function openReport(key: string) {
        reportOrigin.value = {};
        reportCategory.value = "answer";
        reportText.value = "";
        reportKey.value = key;
    }

    async function reportContent() {
        await runAction(async () => {
            await learning.call("/content-reports", "POST", {
                ...reportOrigin.value,
                question_key: reportKey.value,
                category: reportCategory.value,
                message: reportText.value,
            });
            reportKey.value = "";
            reportText.value = "";
            await loadReports();
        });
    }

    // 页面导航与课程切换
    const page = ref("学习地图");
    const sidebarExpanded = ref(false);
    const lesson = shallowRef<Lesson>();

    function homePage() {
        return user.value?.role === "admin"
            ? "系统管理"
            : user.value?.role === "maintainer"
              ? "内容工作台"
              : "学习地图";
    }

    function navigate(destination: string, next?: Lesson) {
        const account = user.value?.id;
        if (page.value === destination) return;
        void changeView(() => {
            if (account !== user.value?.id) return;
            lesson.value = next;
            page.value = destination;
            if (destination === "学习记录") void refreshAll();
        });
    }

    function openMapKnowledge(next: Lesson) {
        navigate("知识点学习", next);
    }

    function returnToMap() {
        navigate("学习地图");
    }

    watch(page, () => {
        if (typeof window !== "undefined") window.scrollTo(0, 0);
    });

    // 账号切换与会话恢复
    watch(
        () => user.value?.id,
        () => {
            flowLoading.value = false;
            reports.value = [];
            reportKey.value = "";
            reportText.value = "";
            counts.value = { total: 0, attempt_count: 0 };
            sidebarExpanded.value = false;
            lesson.value = undefined;
            page.value = homePage();
            if (user.value && location.hash === "#register") {
                window.history.replaceState(window.history.state, "", location.pathname + location.search);
            }
        },
    );

    onMounted(learning.restore);
</script>

<template>
    <NConfigProvider :theme-overrides="theme" :locale="zhCN">
        <template v-if="!user">
            <NAlert v-if="error" type="warning" class="login-error" role="alert">{{ error }}</NAlert>
            <LoginPanel
                :loading="busy"
                @login="learning.login"
                @register="learning.register"
                @clear-error="error = ''"
            />
        </template>
        <div
            v-else
            class="shell"
            :class="{
                'sidebar-expanded': user.role !== 'student' && sidebarExpanded,
                'student-shell': user.role === 'student',
            }"
        >
            <aside id="workspace-sidebar" class="sidebar">
                <a
                    href="#"
                    class="brand"
                    aria-label="Aristotle 首页"
                    title="Aristotle 首页"
                    @click.prevent="navigate(homePage())"
                    ><span class="brand-icon"> <Layers :size="23" /> </span
                    ><span>Aristotle <span class="brand-number">408</span></span></a
                >
                <template v-if="user.role !== 'student'">
                    <button
                        type="button"
                        class="sidebar-toggle"
                        :aria-expanded="sidebarExpanded"
                        aria-controls="workspace-sidebar"
                        :title="sidebarExpanded ? '收起导航' : '展开导航'"
                        :aria-label="sidebarExpanded ? '收起导航' : '展开导航'"
                        @click="sidebarExpanded = !sidebarExpanded"
                    >
                        <component :is="sidebarExpanded ? PanelLeftClose : PanelLeftOpen" :size="19" />
                        <span v-if="sidebarExpanded">收起导航</span>
                    </button>
                    <nav id="primary-nav" aria-label="主导航">
                        <button
                            class="nav-link active"
                            :aria-label="homePage()"
                            :title="homePage()"
                            @click="page = homePage()"
                        >
                            <Layers :size="19" /><span>{{ homePage() }}</span>
                        </button>
                    </nav>
                </template>
                <div class="profile">
                    <NDropdown
                        v-if="user.role === 'student'"
                        trigger="click"
                        placement="right-end"
                        :node-props="() => ({ role: 'menuitem' })"
                        :options="[
                            { label: '学习记录', key: 'history' },
                            { label: '我的资料', key: 'materials' },
                            { label: '退出登录', key: 'logout' },
                        ]"
                        @select="
                            (key) =>
                                key === 'logout'
                                    ? learning.logout()
                                    : navigate(key === 'history' ? '学习记录' : '我的资料')
                        "
                    >
                        <button
                            class="avatar student-avatar"
                            type="button"
                            aria-haspopup="menu"
                            :aria-label="user.username + ' 的用户菜单'"
                            :disabled="busy || mutating"
                        >
                            {{ user.username[0]?.toUpperCase() }}
                        </button>
                    </NDropdown>
                    <span v-else class="avatar" :title="user.username">{{ user.username[0]?.toUpperCase() }}</span>
                    <div>
                        <strong>{{ user.username }}</strong><small v-if="user.role !== 'student'">{{
                            user.role === "admin" ? "系统管理员" : "内容维护者"
                        }}</small>
                    </div>
                    <NButton
                        quaternary
                        circle
                        aria-label="退出登录"
                        :disabled="busy || mutating"
                        @click="learning.logout"
                    >
                        <template #icon>
                            <LogOut :size="16" />
                        </template>
                    </NButton>
                </div>
            </aside>
            <div class="workspace">
                <header v-if="user.role !== 'student'" class="topbar">
                    <span>学习空间 <span class="separator">/</span> {{ page }}</span>
                    <div class="actions">
                        <NButton text size="small" :disabled="busy || mutating" @click="learning.logout"
                            >退出 / 切换账号
                        </NButton>
                    </div>
                </header>
                <main :aria-busy="busy || flowLoading ? 'true' : 'false'">
                    <NAlert v-if="error" type="warning" class="notice" role="alert">{{ error }}</NAlert>
                    <CurriculumMap
                        v-if="user.role === 'student'"
                        :key="user.id"
                        :account="user.id"
                        :active="page === '学习地图'"
                        :call="learning.call"
                        @start="openMapKnowledge"
                    />
                    <template v-if="user.role !== 'student'">
                        <ManagementConsole :key="user.id" :user="user" :call="learning.call" />
                    </template>
                    <template v-else>
                        <div v-if="page === '我的资料'" class="records-header">
                            <button class="lesson-back" @click="returnToMap">
                                <ArrowLeft :size="17" />返回学习地图
                            </button>
                            <div>
                                <h1>
                                    {{ page }}
                                </h1>
                            </div>
                        </div>
                        <NAlert v-if="!state" type="info" class="notice">{{
                            busy ? "正在读取学习数据…" : "尚未取得学习数据，请确认服务可用后刷新。"
                        }}</NAlert>
                        <LessonSpace
                            v-if="page === '知识点学习' && lesson"
                            :key="JSON.stringify([lesson.location.point.id, lesson.paperEntry?.id])"
                            :lesson="lesson"
                            :account="user.id"
                            :call="learning.call"
                            @back="returnToMap"
                        />
                        <MaterialsWorkspace v-else-if="page === '我的资料'" :key="user.id" :call="learning.call" />
                        <div v-else-if="page === '学习记录'" class="records-page">
                            <header class="records-header">
                                <button class="lesson-back" @click="returnToMap">
                                    <ArrowLeft :size="17" />返回学习地图
                                </button>
                                <h1>学习记录</h1>
                                <button v-if="counts.total || history.total" class="records-jump" @click="showAttempts">
                                    作答记录 · {{ counts.total ? counts.attempt_count : history.total }}
                                    <ArrowDown :size="16" />
                                </button>
                                <NButton text :loading="busy" @click="reloadRecords"
                                    ><template #icon><RefreshCw :size="15" /></template>刷新学习状态</NButton
                                >
                            </header>
                            <LearningRecords
                                :key="user.id + ':' + recordRefresh"
                                :call="learning.call"
                                @report="reportRound"
                                @counts="counts = $event"
                            >
                                <template #statistics>
                                    <details v-if="history.total" class="panel" :open="!counts.total">
                                        <summary>普通练习统计 · {{ history.total }} 次作答</summary>
                                        <HistoryStats :history="history" :call="learning.call" />
                                    </details>
                                </template>
                                <template #legacy>
                                    <h2 v-if="history.total" id="legacy-heading" tabindex="-1">作答记录</h2>
                                    <HistoryList
                                        :history="history"
                                        :busy="busy"
                                        @report="openReport"
                                        @more="learning.loadMore"
                                    />
                                </template>
                            </LearningRecords>
                            <NModal
                                :show="!!reportKey"
                                preset="card"
                                title="报告题目问题"
                                style="width: min(500px, 94vw)"
                                @close="reportKey = ''"
                                @update:show="
                                    (v) => {
                                        if (!v) reportKey = '';
                                    }
                                "
                            >
                                <section class="report-form">
                                    <NSelect
                                        v-model:value="reportCategory"
                                        :options="[
                                            { label: '答案问题', value: 'answer' },
                                            { label: '解析问题', value: 'explanation' },
                                            { label: '认知标签问题', value: 'label' },
                                        ]"
                                    />
                                    <NInput
                                        v-model:value="reportText"
                                        type="textarea"
                                        placeholder="说明你发现的问题"
                                        aria-label="问题说明"
                                    />
                                    <div class="actions">
                                        <NButton
                                            type="primary"
                                            :disabled="!reportText.trim() || flowLoading"
                                            @click="reportContent"
                                            >提交报告
                                        </NButton>
                                        <NButton @click="reportKey = ''">取消</NButton>
                                    </div>
                                </section>
                            </NModal>
                            <details v-if="reports.length" class="panel">
                                <summary>我的问题报告 · {{ reports.length }} 项</summary>
                                <p v-for="r in reports" :key="r.id">
                                    {{ r.message }}<br />处理结论：{{ r.resolution || "等待维护者复核" }}
                                </p>
                            </details>
                        </div>
                    </template>
                    <NButton
                        v-if="user.role !== 'student'"
                        class="mobile-logout"
                        secondary
                        :disabled="busy || mutating"
                        @click="learning.logout"
                    >
                        退出 / 切换账号
                    </NButton>
                </main>
            </div>
        </div>
        <TutorPanel
            v-if="user?.role === 'student' && page === '知识点学习' && lesson"
            :key="user.id + lesson.location.point.id"
            :call="learning.call"
            :point="lesson.location.point"
        />
    </NConfigProvider>
</template>

<style scoped>
    .brand-number {
        font: inherit;
    }

    .brand > span:last-child {
        min-width: 0;
        white-space: nowrap;
    }

    .brand-icon {
        flex-shrink: 0;
    }

    .shell {
        --rail-width: 64px;
    }
    .shell.sidebar-expanded {
        --rail-width: 244px;
    }
    .sidebar {
        width: var(--rail-width);
        padding: 18px 8px 12px;
        overflow-y: auto;
        z-index: 5;
    }
    .shell .workspace {
        margin-left: var(--rail-width);
    }
    .sidebar .brand,
    .sidebar-toggle,
    .sidebar .nav-link {
        display: flex;
        justify-content: center;
        align-items: center;
    }
    .sidebar .brand {
        margin: 0 0 12px;
    }
    .sidebar-toggle,
    .sidebar .nav-link {
        width: 100%;
        min-height: 44px;
        padding: 8px;
        gap: 10px;
        border-radius: 8px;
    }
    .sidebar-toggle {
        background: transparent;
        color: #526c62;
        cursor: pointer;
        border: 0;
        font: inherit;
        margin-bottom: 8px;
    }
    .sidebar-toggle:hover {
        background: #eef6f1;
    }
    .sidebar nav {
        margin: 0;
    }
    .sidebar .profile {
        display: flex;
        flex-direction: column;
        margin-top: auto;
        gap: 6px;
    }
    .shell:not(.sidebar-expanded) .sidebar :is(.brand > span:last-child, .nav-link span, .profile > div) {
        display: none;
    }
    .sidebar-expanded .sidebar {
        padding-inline: 14px;
    }
    .sidebar-expanded .sidebar :is(.brand, .nav-link, .sidebar-toggle) {
        justify-content: flex-start;
    }
    .sidebar-expanded .sidebar :is(.brand > span:last-child, .nav-link span) {
        display: inline;
    }
    .sidebar-expanded .profile {
        flex-direction: row;
    }

    @media (max-width: 600px) {
        .shell .workspace {
            margin-left: 0;
        }
        .sidebar {
            width: 100%;
            padding: 6px 12px;
            flex-direction: row;
            align-items: center;
            gap: 6px;
        }
        .sidebar .brand,
        .sidebar-toggle {
            width: auto;
            margin: 0;
        }
        .sidebar nav {
            flex: 1;
            justify-content: flex-end;
        }
        .sidebar .nav-link {
            width: auto;
            flex-direction: row;
        }
        .sidebar .profile {
            display: none;
        }
        .sidebar-expanded:not(.student-shell) .sidebar {
            flex-wrap: wrap;
        }
        .sidebar-expanded:not(.student-shell) .sidebar nav {
            flex-basis: 100%;
            justify-content: flex-start;
        }
        .student-shell .sidebar .brand > span:last-child {
            display: none;
        }
        .student-shell .sidebar .profile {
            flex-shrink: 0;
        }
    }
    .student-avatar {
        cursor: pointer;
        border: 0;
        flex-shrink: 0;
    }
    @media (max-width: 600px) {
        .student-shell .sidebar .profile {
            display: flex;
            margin: 0 0 0 auto;
            padding: 0;
            border: 0;
        }
        .student-shell .sidebar .profile > div,
        .student-shell .sidebar .profile > .n-button {
            display: none;
        }
    }
</style>
