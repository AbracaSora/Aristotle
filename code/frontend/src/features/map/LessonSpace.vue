<script setup lang="ts">
    import { questionContext } from "./masterySheet";
    import { ref, onBeforeUnmount, onMounted, watch } from "vue";
    import { ArrowLeft, ChevronDown, CircleCheck, LockKeyhole } from "lucide-vue-next";
    import { courseLabel, type CourseCall, type CourseProgress } from "./course";
    import { goal, subjectTitle, unlocks, type Lesson } from "./journey";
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

    const adaptive = ref(false);
    const progress = ref(props.lesson.before[point.id]);
    // 只在尚未作答时介绍知识点，确认后再挂载预设练习。
    const introducing = ref(!directId && progress.value.completed_count === 0);
    const prerequisites = point.prerequisite_ids.flatMap((id) => {
        const previous = props.lesson.catalog.get(id);
        return previous ? [previous.point.name] : [];
    });
    function beginPractice() {
        void changeView(() => {
            introducing.value = false;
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
        <header class="lesson-top">
            <button v-if="paperOpen" type="button" class="lesson-back" @click="closePaper">
                <ArrowLeft :size="16" />{{ directId ? "返回学习地图" : "返回本轮结果" }}
            </button>
            <button v-else type="button" class="lesson-back" @click="$emit('back')">
                <ArrowLeft :size="16" />返回学习地图
            </button>
            <div class="lesson-context">
                <span>{{ subjectTitle(subject) }} / {{ chapter.name }}</span>
                <template v-if="!introducing">
                    /
                    <h1>{{ point.name }}</h1></template
                >
                <span v-if="paperOpen"> / 最终小测</span>
            </div>
        </header>
        <PointIntro
            v-if="introducing"
            :point="point"
            :total="progress.total_count"
            :prerequisites="prerequisites"
            @begin="beginPractice"
        />
        <section v-else aria-label="课程掌握进度" :class="{ 'lesson-results': showingResults && !paperOpen }">
            <p v-if="error" role="alert">
                进度未同步。{{ error }} <button type="button" class="soft" @click="refresh">重试</button>
            </p>
            <PresetPractice
                v-if="!directId"
                v-show="!paperOpen"
                :knowledge-id="point.id"
                :call="call"
                :unlocked="unlocked"
                :progress="progress"
                :syncing="syncing || !!error"
                @back="$emit('back')"
                @changed="refresh"
                @adaptive="adaptive = $event"
                @results="showingResults = $event"
            />
            <details v-if="showingResults" v-show="!paperOpen" class="milestone">
                <summary>
                    <component :is="progress.prerequisite_qualified ? CircleCheck : LockKeyhole" :size="17" />
                    {{ syncing ? "正在同步课程进度…" : goal(progress) }}
                    <ChevronDown :size="15" class="disclosure-arrow" />
                </summary>
                <div>
                    <h3>课程进度 · {{ courseLabel(progress) }}</h3>
                    <span
                        >{{ adaptive ? "本轮原题答对" : "各题最近一次答对" }}
                        {{ progress.latest_correct_count }} 道</span
                    >
                </div>
            </details>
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
                />
            </KeepAlive>
        </section>
    </section>
</template>
