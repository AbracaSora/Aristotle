<script setup lang="ts">
    import { questionContext } from "./masterySheet";
    import { ref, onBeforeUnmount, onMounted, watch } from "vue";
    import { ArrowLeft } from "lucide-vue-next";
    import { type CourseCall, type CourseProgress } from "./course";
    import { subjectTitle, unlocks, type Lesson } from "./journey";
    import PersonalPractice from "./PersonalPractice.vue";
    import PointIntro from "./PointIntro.vue";
    import { changeView } from "./viewChange";
    import PresetPractice from "./PresetPractice.vue";
    import { usePaperPage } from "./usePaperPage";
    import FinalPaper from "./FinalPaper.vue";

    const props = defineProps<{ lesson: Lesson; account: string; call: CourseCall }>();
    const emit = defineEmits<{ back: [] }>();
    const { point, chapter, subject } = props.lesson.location;

    // 进度与新解锁的知识点
    const showingResults = ref(false);
    const { selected, paperOpen, openPaper, closePaper } = usePaperPage(showingResults);
    const directId = props.lesson.paperEntry?.id;
    onMounted(() => {
        if (!directId) return;
        selected.value = directId;
        openPaper();
    });
    watch(paperOpen, (open) => {
        questionContext(null);
        if (directId && !open) emit("back");
    });

    const progress = ref(props.lesson.before[point.id]);
    // 普通练习先展示简介，只有直接进入小测时跳过。
    type LessonView = "intro" | "drill" | "practice";
    const openingDrill = ref(false);
    const drillOrigin = ref<"intro" | "practice">("intro");
    const view = ref<LessonView>(directId ? "practice" : "intro");
    const prerequisites = point.prerequisite_ids.flatMap((id) => {
        const previous = props.lesson.catalog.get(id);
        return previous ? [previous.point.name] : [];
    });
    function showView(next: LessonView) {
        questionContext(null);
        void changeView(() => {
            if (next === "drill" && view.value !== "drill") drillOrigin.value = view.value;
            openingDrill.value = false;
            view.value = next;
            window.scrollTo(0, 0);
        });
    }

    const unlocked = ref<string[]>([]);
    const error = ref("");
    const syncing = ref(false);

    // 进度同步
    let ticket = 0;

    async function refresh() {
        const request = ++ticket;
        syncing.value = true;
        error.value = "";
        try {
            const rows = await props.call<CourseProgress[]>("/progress");
            if (request !== ticket) return;
            const current = rows.find((row) => row.knowledge_id === point.id);
            if (!current) throw new Error("课程已更新，请返回地图重新进入。");
            progress.value = current;
            unlocked.value = unlocks(props.lesson, rows);
        } catch (reason) {
            if (request === ticket) error.value = reason instanceof Error ? reason.message : "进度更新失败";
        } finally {
            if (request === ticket) syncing.value = false;
        }
    }

    onBeforeUnmount(() => {
        ticket++;
        questionContext(null);
    });
</script>
<template>
    <section class="lesson" aria-label="知识点答题">
        <header v-if="view === 'intro'" class="lesson-top">
            <button type="button" class="lesson-back" @click="$emit('back')">
                <ArrowLeft :size="16" />返回学习地图
            </button>
            <div class="lesson-context">
                <span>{{ subjectTitle(subject) }} / {{ chapter.name }}</span>
            </div>
        </header>
        <section
            v-if="openingDrill || view === 'drill'"
            v-show="view === 'drill'"
            class="practice-stage"
            aria-label="个人 AI 加练"
        >
            <PersonalPractice
                :call="call"
                :knowledge-id="point.id"
                :from-practice="drillOrigin === 'practice'"
                @ready="openingDrill && showView('drill')"
                @back="showView(drillOrigin)"
            />
        </section>
        <PointIntro
            v-if="view === 'intro'"
            :resume="progress.completed_count > 0"
            :opening-drill="openingDrill"
            @drill="openingDrill = true"
            :point="point"
            :call="call"
            :total="progress.total_count"
            :prerequisites="prerequisites"
            @begin="showView('practice')"
        />
        <section
            v-else-if="view === 'practice'"
            aria-label="课程掌握进度"
            :class="{ 'lesson-results': showingResults && !paperOpen }"
        >
            <p v-if="error" role="alert">
                进度未同步。{{ error }} <button type="button" class="soft" @click="refresh">重试</button>
            </p>
            <PresetPractice
                :account="account"
                v-if="!directId"
                v-show="!paperOpen"
                :knowledge-id="point.id"
                :call="call"
                :unlocked="unlocked"
                :progress="progress"
                :syncing="syncing || !!error"
                @drill="showView('drill')"
                @back="$emit('back')"
                @changed="refresh"
                @results="showingResults = $event"
            />
            <KeepAlive>
                <FinalPaper
                    v-if="showingResults || directId"
                    :account="account"
                    :entry="lesson.paperEntry"
                    :knowledge-id="point.id"
                    :eligible="progress.ai_test_eligible"
                    :call="call"
                    :opened="paperOpen || !!directId"
                    @selected="selected = $event"
                    @open="openPaper"
                    @changed="refresh"
                    @back="directId ? closePaper() : emit('back')"
                >
                    <button v-if="paperOpen" type="button" class="lesson-back" @click="closePaper">
                        <ArrowLeft :size="16" />{{ directId ? "返回学习地图" : "返回本轮结果" }}
                    </button>
                </FinalPaper>
            </KeepAlive>
        </section>
    </section>
</template>
