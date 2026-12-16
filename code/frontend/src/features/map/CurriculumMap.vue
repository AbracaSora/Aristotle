<script setup lang="ts">
    import { computed, nextTick, ref, watch } from "vue";
    import {
        NAlert,
        NButton,
        NCollapseTransition,
        NDrawer,
        NDrawerContent,
        NProgress,
        NSkeleton,
        NTab,
        NTabs,
    } from "naive-ui";
    import {
        ArrowUpRight,
        Circle,
        ChevronDown,
        ChevronUp,
        ChevronRight,
        ChevronLeft,
        List,
        Map as MapIcon,
        LockKeyhole,
        Check,
        Flag,
        X,
    } from "lucide-vue-next";
    import MapPaperEntry from "./MapPaperEntry.vue";
    import MapGuide from "./MapGuide.vue";
    import {
        chapterEdges,
        marker,
        practiceAction,
        practiceHint,
        prerequisiteTags,
        reachablePrerequisite,
        recommend,
    } from "./mapGuidance";
    import TerrainMap from "./TerrainMap.vue";
    import {
        canPractice,
        readCourseMap,
        flagColor,
        courseStates,
        courseState,
        type CourseCall,
        type Subject,
    } from "./course";
    import { usePointHighlight } from "./pointHighlight";
    import { changeView } from "./viewChange";
    import { directory, needsCorrection, subjectTitle, type Lesson, type ProgressTable } from "./journey";

    const props = defineProps<{ account: string; active: boolean; call: CourseCall }>();
    const emit = defineEmits<{ start: [lesson: Lesson] }>();

    // 课程目录与学习进度
    const subjects = ref<Subject[]>([]);
    const progress = ref<ProgressTable>({});
    const subjectId = ref("");
    const chapterId = ref("");
    const selected = ref("");
    const expanded = ref("");

    const subject = computed(() => subjects.value.find((item) => item.id === subjectId.value));
    const chapter = computed(() => subject.value?.chapters.find((item) => item.id === chapterId.value));
    const points = computed(() => chapter.value?.knowledge_points ?? []);
    const locations = computed(() => directory(subjects.value));
    const subjectPoints = computed(() => subject.value?.chapters.flatMap((c) => c.knowledge_points) ?? []);
    const mastered = computed(
        () => subjectPoints.value.filter((p) => progress.value[p.id]?.status === "mastered").length,
    );

    // 最近学习与推荐
    const recent = ref("");
    const storageKey = "aristotle:last-point:" + props.account;
    const beginner = computed(() => !Object.values(progress.value).some((row) => row.completed_count));
    const suggested = computed(() =>
        recommend(chapter.value ? points.value : subjectPoints.value, progress.value, recent.value),
    );
    const lastChapter = computed(() => locations.value.get(recent.value)?.chapter.id);
    const recommendation = computed(() => {
        const point = suggested.value;
        if (!point) return;
        const id = chapter.value ? point.id : locations.value.get(point.id)?.chapter.id;
        if (id) return { id, label: marker(point.id, progress.value, recent.value) };
    });

    // 章节与知识点卡片
    const chapters = computed(() =>
        (subject.value?.chapters ?? []).map((c) => {
            const open = c.knowledge_points.filter((p) => canPractice(progress.value[p.id])).length;
            const total = c.knowledge_points.length;
            const locked = !open && c.knowledge_points.some((p) => progress.value[p.id]?.total_count);
            const info = open ? `可学习 ${open} / ${total}` : locked ? "待解锁" : "暂无练习";
            return { id: c.id, name: c.name, locked, info };
        }),
    );
    const routes = computed(() =>
        points.value.map((point) => {
            const row = progress.value[point.id];
            const target = reachablePrerequisite(point, locations.value, progress.value);
            const primary = suggested.value?.id === point.id;
            const hint = practiceHint(row);
            const correction = !!row && canPractice(row) && needsCorrection(row);
            const label = primary && !row.completed_count ? recommendation.value?.label : "";
            const tags = prerequisiteTags(point, progress.value);
            const completed = canPractice(row) && row.completed_count >= row.total_count;
            const expandable = !!tags.length || completed;
            return {
                completed,
                expandable,
                point,
                row,
                primary,
                target,
                hint,
                correction,
                label,
                tags,
                action: practiceAction(row),
            };
        }),
    );
    const current = computed(() => routes.value.find((r) => r.point.id === selected.value));
    const firstStep = computed(() => {
        if (routes.value.some((r) => r.action)) return;
        return routes.value.find((r) => r.target)?.target;
    });

    function badge(id: string, last?: string) {
        if (id === recommendation.value?.id) return recommendation.value.label;
        return id === last ? "上次学习" : "";
    }

    // 知识点状态与先修标签
    function statusText(id: string) {
        const row = progress.value[id];
        if (!row?.total_count) return courseStates.unavailable.label;
        if (!canPractice(row)) return "未解锁";
        const label = row.status === "mastered" ? "已掌握（小测通过）" : pointState(id).label;
        const correct = row.completed_count ? ` · 答对 ${row.latest_correct_count} 题` : "";
        return `${label} · 已答 ${row.completed_count}/${row.total_count}${correct}`;
    }

    function pointState(id: string) {
        const row = progress.value[id];
        return row?.total_count ? courseState(row) : courseStates.unavailable;
    }

    function tagLabel(id: string, qualified: boolean) {
        const item = locations.value.get(id);
        const chapterName = item?.chapter.id === chapterId.value ? "" : item?.chapter.name;
        return [qualified ? "先修已达标" : "先学", item?.point.name, chapterName].filter(Boolean).join(" · ");
    }

    function toggleDetails(id: string) {
        expanded.value = expanded.value === id ? "" : id;
        selected.value = id;
    }

    // 地图与列表切换
    const view = ref("map");
    const listOnly = computed(() => view.value === "list");

    function switchView(value: string) {
        void changeView(() => {
            view.value = value;
        });
    }

    // 科目与章节导航
    function changeSubject(id: string) {
        expanded.value = "";
        subjectId.value = id;
        chapterId.value = "";
        selected.value = "";
    }

    function openChapter(id: string) {
        if (id === chapterId.value) return;
        const subject = subjectId.value;
        void changeView(() => {
            if (subjectId.value === subject) changeChapter(id);
        });
    }

    function changeChapter(id: string) {
        expanded.value = "";
        chapterId.value = id;
        selected.value = points.value.some((p) => p.id === recent.value) ? recent.value : "";
    }

    // 手机详情与定位高亮
    const sheetOpen = ref(false);
    const sheetTitle = ref<HTMLElement>();
    const pointHighlight = usePointHighlight();
    let pendingUnlock = "";

    // 知识点定位与解锁跳转
    async function locatePoint(id: string) {
        const location = locations.value.get(id);
        if (!location) return;
        subjectId.value = location.subject.id;
        chapterId.value = location.chapter.id;
        selected.value = id;
        expanded.value = current.value?.expandable ? id : "";
        await nextTick();
        const title = document.getElementById("map-point-" + id);
        title?.focus();
        return title?.closest<HTMLElement>(".curriculum-node");
    }

    function goToUnlock(id: string) {
        if (sheetOpen.value) {
            pendingUnlock = id;
            sheetOpen.value = false;
            return;
        }
        void locateAndHighlight(id);
    }

    async function locateAndHighlight(id: string) {
        const card = await locatePoint(id);
        if (!card || !props.active || selected.value !== id) return;
        card.scrollIntoView({ block: "nearest", behavior: "instant" });
        pointHighlight.highlight(card);
    }

    function highlightSheetTitle() {
        if (sheetOpen.value && sheetTitle.value) pointHighlight.highlight(sheetTitle.value);
    }

    function afterSheetClose() {
        const id = pendingUnlock;
        pendingUnlock = "";
        if (id && !sheetOpen.value) void locateAndHighlight(id);
    }

    // 练习入口与旗帜选择
    const repeatHint = "「继续学习」重练预设题，保留小测进度。";
    let returnPoint = "";
    function start(id: string, paperEntry?: Lesson["paperEntry"]) {
        const location = locations.value.get(id);
        if (loading.value || !location || !canPractice(progress.value[id])) return;
        selected.value = recent.value = id;
        chapterId.value = location.chapter.id;
        try {
            sessionStorage.setItem(storageKey, id);
        } catch {
            /* In-memory selection remains available. */
        }
        returnPoint = paperEntry ? id : "";
        emit("start", { paperEntry, location, before: progress.value, catalog: locations.value });
    }

    function select(id: string) {
        if (!props.active || loading.value || listOnly.value) return;
        if (!chapter.value) return openChapter(id);
        if (!window.matchMedia("(max-width: 700px)").matches) return void locateAndHighlight(id);
        selected.value = id;
        sheetOpen.value = true;
    }

    // 地图图例与旗帜颜色
    const legend = [
        { label: "可学习", color: flagColor(0, 1, 0) },
        { label: "练习中", color: flagColor(1, 2, 0) },
        { label: "已做完 · 有错题", color: flagColor(1, 1, 0) },
        { label: "已做完 · 全对", color: flagColor(1, 1, 1) },
        { label: "未开放", color: "#adb7b5" },
    ];

    function pointColor(id: string) {
        const row = progress.value[id];
        if (!canPractice(row)) return "#adb7b5";
        return flagColor(row.completed_count, row.total_count, row.latest_correct_count);
    }

    // 地形预加载与先修连线
    const regionsFor = (s?: Subject) =>
        (s?.chapters ?? []).map((c) => ({
            id: c.id,
            title: c.name,
            description: c.knowledge_points.length + " 个知识点",
        }));
    const regions = computed(() => regionsFor(subject.value));
    const preload = computed(() =>
        subjects.value
            .filter((s) => s.id !== subjectId.value && s.chapters.length)
            .slice(0, 3)
            .map((s) => ({ id: s.id, regions: regionsFor(s) })),
    );
    const visibleNodes = computed(() =>
        chapter.value
            ? points.value.map((p) => ({
                  id: p.id,
                  title: p.name,
                  description: pointState(p.id).label,
                  locked: !canPractice(progress.value[p.id]),
                  color: pointColor(p.id),
              }))
            : regions.value,
    );
    const edges = computed(() => chapterEdges(points.value));

    // 课程加载与请求时序
    const loading = ref(true);
    const error = ref("");

    let request = 0;

    function initialSubject() {
        try {
            recent.value = sessionStorage.getItem(storageKey) ?? "";
        } catch {
            /* Storage is optional. */
        }
        if (!locations.value.has(recent.value) || !canPractice(progress.value[recent.value])) recent.value = "";
        const fallback = recommend(
            [...locations.value.values()].map((item) => item.point),
            progress.value,
            "",
        );
        const resume = locations.value.get(recent.value || fallback?.id || "");
        return resume?.subject ?? subjects.value.find((s) => s.chapters.length) ?? subjects.value[0];
    }

    async function load() {
        const ticket = ++request;
        loading.value = true;
        error.value = "";
        try {
            const { catalog, progress: byId } = await readCourseMap(props.call);
            if (ticket !== request) return;
            subjects.value = catalog;
            progress.value = byId;
            if (!subject.value) changeSubject(initialSubject()?.id ?? "");
            if (!chapter.value) changeChapter("");
            if (!current.value) selected.value = "";
            if (returnPoint && selected.value === returnPoint) expanded.value = returnPoint;
            returnPoint = "";
            if (selected.value && typeof document !== "undefined") {
                loading.value = false;
                await nextTick();
                if (ticket !== request) return;
                document.getElementById("map-point-" + selected.value)?.scrollIntoView({ block: "nearest" });
            }
        } catch (reason) {
            if (ticket !== request) return;
            error.value = reason instanceof Error ? reason.message : "课程读取失败";
        } finally {
            if (ticket === request) loading.value = false;
        }
    }

    // 目录滚动与页面生命周期
    const panel = ref<HTMLElement>();

    watch(
        [chapterId, subjectId, loading],
        () => {
            if (loading.value || !panel.value || typeof document === "undefined") return;
            const container = panel.value;
            container.scrollTop = 0;
            const item =
                container.querySelector<HTMLElement>(".current") ?? container.querySelector<HTMLElement>(".suggested");
            if (!item || item.getBoundingClientRect().bottom <= container.getBoundingClientRect().bottom) return;
            container.scrollTop = item.getBoundingClientRect().top - container.getBoundingClientRect().top - 70;
        },
        { flush: "post" },
    );

    watch([selected, view, loading, sheetOpen], pointHighlight.clear);

    watch(
        () => props.active,
        (active) => {
            if (active) return void load();
            request++;
            pendingUnlock = "";
            pointHighlight.clear();
            expanded.value = "";
            sheetOpen.value = false;
        },
        { immediate: true },
    );
</script>

<template>
    <section class="atlas" :hidden="!active" :aria-busy="loading" aria-label="408 课程地图">
        <header class="map-title">
            <h1>学习地图</h1>
            <NTabs
                v-if="subject"
                :value="view"
                @update:value="switchView"
                class="view-switch"
                type="segment"
                size="small"
            >
                <NTab name="map"
                    ><button type="button" :aria-pressed="!listOnly"><MapIcon :size="16" />地图</button></NTab
                >
                <NTab name="list"
                    ><button type="button" :aria-pressed="listOnly"><List :size="16" />列表</button></NTab
                >
            </NTabs>
        </header>
        <template v-if="loading && !subject">
            <span role="status">正在读取课程进度…</span>
            <NSkeleton height="320px" :sharp="false" />
        </template>
        <NAlert v-else-if="error" type="warning">{{ error }} <NButton text @click="load">重新加载</NButton></NAlert>
        <p v-else-if="!subject">暂无已发布课程。<NButton text @click="load">重新加载</NButton></p>
        <template v-else>
            <nav class="subjects" aria-label="科目">
                <NTabs type="line" justify-content="space-between" :value="subjectId" @update:value="changeSubject">
                    <NTab v-for="s in subjects" :key="s.id" :name="s.id">
                        <button
                            type="button"
                            :aria-pressed="s.id === subjectId"
                            @click="s.id === subjectId && openChapter('')"
                        >
                            {{ subjectTitle(s) }}
                        </button>
                    </NTab>
                </NTabs>
            </nav>
            <div class="chapter-bar">
                <button v-if="chapter" type="button" class="soft" @click="openChapter('')">
                    <ChevronLeft :size="16" />返回章节
                </button>
                <h2>{{ chapter?.name || subjectTitle(subject) }}</h2>
                <span>本科目已掌握 {{ mastered }} / {{ subjectPoints.length }}</span>
            </div>
            <p v-if="!subject.chapters.length">本科目暂无已发布章节。</p>
            <p v-else-if="chapter && !points.length">本章节暂无已发布知识点。</p>
            <div v-else class="atlas-grid" :class="{ single: listOnly }">
                <div class="map-column" :hidden="listOnly">
                    <TerrainMap
                        :visible="active && !listOnly && !loading"
                        :subject-id="subject.id"
                        :regions="regions"
                        :preload="preload"
                        :nodes="visibleNodes"
                        :focus-region="chapterId"
                        :recommendation="recommendation"
                        :selected="selected"
                        :edges="edges"
                        :overview="!chapter"
                        @select="select"
                    />
                    <div v-if="chapter" class="flag-key">
                        <span>点选旗帜 · 先修 → 后续</span>
                        <span v-for="item in legend" :key="item.label"
                            ><Flag :size="14" :fill="item.color" />{{ item.label }}</span
                        >
                    </div>
                </div>
                <div class="route-panel" ref="panel">
                    <MapGuide
                        :account="account"
                        :chapter="!!chapter"
                        :list="listOnly"
                        :beginner="beginner"
                        :count="visibleNodes.length"
                    />
                    <nav v-if="!chapter" aria-label="选择章节">
                        <button
                            v-for="(c, i) in chapters"
                            :key="c.id"
                            class="chapter-link"
                            type="button"
                            :class="{ suggested: c.id === recommendation?.id }"
                            :aria-label="c.name"
                            :aria-description="[badge(c.id, lastChapter), c.info].join(' ')"
                            @click="openChapter(c.id)"
                        >
                            <span aria-hidden="true">{{ String(i + 1).padStart(2, "0") }}</span>
                            <b
                                >{{ c.name }}
                                <em v-if="badge(c.id, lastChapter)" class="waymark">{{
                                    badge(c.id, lastChapter)
                                }}</em></b
                            >
                            <small><LockKeyhole v-if="c.locked" :size="13" />{{ c.info }}</small
                            ><ChevronRight :size="16" />
                        </button>
                    </nav>
                    <p v-if="firstStep" class="locked-chapter">
                        本章暂未解锁，先到「{{ firstStep.chapter.name }}」学习「{{ firstStep.point.name }}」。
                    </p>
                    <article
                        v-for="{
                            completed,
                            expandable,
                            point: p,
                            row,
                            primary,
                            target,
                            hint,
                            correction,
                            label,
                            tags,
                            action,
                        } in routes"
                        :key="p.id"
                        class="curriculum-node"
                        :class="{ current: p.id === selected, suggested: primary }"
                    >
                        <div class="node-main">
                            <div class="point-summary">
                                <button
                                    v-if="expandable"
                                    type="button"
                                    class="point-title point-toggle"
                                    :id="'map-point-' + p.id"
                                    :aria-expanded="expanded === p.id"
                                    :aria-label="p.name + '的学习详情'"
                                    @click="toggleDetails(p.id)"
                                >
                                    <LockKeyhole v-if="!action" :size="15" />
                                    <Check v-else-if="row.status === 'mastered'" :size="16" />
                                    <strong>{{ p.name }}</strong>
                                    <component :is="expanded === p.id ? ChevronUp : ChevronDown" :size="15" />
                                </button>
                                <div v-else class="point-title" :id="'map-point-' + p.id" tabindex="-1">
                                    <LockKeyhole v-if="!action" :size="15" />
                                    <Check v-else-if="row.status === 'mastered'" :size="16" />
                                    <strong>{{ p.name }}</strong>
                                </div>
                                <p v-if="!action">
                                    <template
                                        v-if="
                                            target &&
                                            (expanded !== p.id || !p.prerequisite_ids.includes(target.point.id))
                                        "
                                        >先学「{{ target.point.name }}」</template
                                    >
                                    <template v-else>{{ statusText(p.id) }}</template>
                                </p>
                                <p v-else-if="!row.completed_count">
                                    <em v-if="label" class="waymark">{{ label }}</em>共 {{ row.total_count }} 道练习题
                                </p>
                                <div v-else-if="row.completed_count < row.total_count" class="point-progress">
                                    <NProgress
                                        type="line"
                                        :percentage="Math.round((100 * row.completed_count) / row.total_count)"
                                        :show-indicator="false"
                                        :height="6"
                                        color="#218464"
                                        rail-color="#dce9e1"
                                        aria-hidden="true"
                                    />
                                    <span>已答 {{ row.completed_count }}/{{ row.total_count }} 题</span>
                                </div>
                                <p v-else>
                                    {{ row.status === "mastered" ? "已掌握" : "已完成" }} · {{ row.completed_count }}/{{
                                        row.total_count
                                    }}
                                    题
                                </p>
                            </div>
                            <NButton
                                v-if="action"
                                :bordered="false"
                                :class="primary ? 'solid' : 'soft'"
                                :disabled="loading"
                                @click="start(p.id)"
                                >{{ action }}</NButton
                            >
                            <NButton
                                v-else-if="target"
                                :bordered="false"
                                class="soft"
                                :disabled="loading"
                                @click="goToUnlock(target.point.id)"
                                >前往解锁</NButton
                            >
                        </div>
                        <p v-if="correction" class="goal">{{ hint }}</p>
                        <p v-else-if="completed && action === '继续学习'" class="repeat-note">{{ repeatHint }}</p>
                        <NCollapseTransition v-if="expandable" :show="expanded === p.id">
                            <div class="point-details">
                                <span v-if="tags.length">{{ action ? "先修知识" : "待达标的先修知识" }}</span>
                                <div v-if="tags.length" class="prerequisites">
                                    <template v-for="{ id, qualified } in tags" :key="id">
                                        <button
                                            v-if="locations.has(id)"
                                            type="button"
                                            :class="{ qualified }"
                                            :aria-label="tagLabel(id, qualified)"
                                            @click="locateAndHighlight(id)"
                                        >
                                            <component :is="qualified ? Check : Circle" :size="14" aria-hidden="true" />
                                            <span>{{ locations.get(id)?.point.name }}</span>
                                            <ArrowUpRight :size="14" aria-hidden="true" />
                                        </button>
                                        <small v-else>先修内容暂不可用</small>
                                    </template>
                                </div>
                                <MapPaperEntry
                                    :account="account"
                                    v-if="action && active && expanded === p.id && !loading"
                                    :knowledge-id="p.id"
                                    :completed="completed"
                                    :eligible="row.ai_test_eligible"
                                    :call="call"
                                    @enter="start(p.id, $event)"
                                />
                            </div>
                        </NCollapseTransition>
                    </article>
                </div>
            </div>
        </template>
        <NDrawer
            v-model:show="sheetOpen"
            @after-enter="highlightSheetTitle"
            @after-leave="afterSheetClose"
            placement="bottom"
            height="min(75dvh, 280px)"
            aria-label="知识点详情"
            style="border-radius: 22px 22px 0 0"
        >
            <NDrawerContent class="point-sheet" v-if="current">
                <NButton quaternary circle class="close" aria-label="关闭详情" @click="sheetOpen = false"
                    ><X :size="18"
                /></NButton>
                <h2 ref="sheetTitle">{{ current.point.name }}</h2>
                <p>{{ statusText(selected) }}</p>
                <p v-if="current.completed && current.action === '继续学习'">{{ repeatHint }}</p>
                <p v-else-if="current.hint">{{ current.hint }}</p>
                <p v-if="current.target">
                    先学「{{ current.target.chapter.name }}」中的「{{ current.target.point.name }}」。
                </p>
                <p v-if="current.point.description">{{ current.point.description }}</p>
                <NButton
                    type="primary"
                    v-if="current.action"
                    @click="
                        sheetOpen = false;
                        start(selected);
                    "
                    >{{ current.action }}</NButton
                >
                <NButton v-else-if="current.target" @click="goToUnlock(current.target.point.id)">前往解锁</NButton>
            </NDrawerContent>
        </NDrawer>
    </section>
</template>
