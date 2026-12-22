<script setup lang="ts">
    import { onMounted, ref } from "vue";
    import { NButton } from "naive-ui";
    import { ArrowRight, BookOpen, Sparkles } from "lucide-vue-next";
    import PointPortrait from "./PointPortrait.vue";
    import type { CourseCall, CoursePoint } from "./course";
    import introductions from "./pointIntros.json";

    const props = defineProps<{
        point: CoursePoint;
        call: CourseCall;
        total: number;
        prerequisites: string[];
        resume: boolean;
        openingDrill?: boolean;
    }>();
    defineEmits<{ begin: []; drill: [] }>();

    const showPortrait = import.meta.env.VITE_SHOW_POINT_PORTRAIT === "true";
    const title = ref<HTMLElement>();
    const name = props.point.name.trim();
    const description = props.point.description?.trim();
    const local = Object.prototype.hasOwnProperty.call(introductions, name)
        ? introductions[name as keyof typeof introductions]
        : "";
    const summary = description && description !== name ? description : local;
    onMounted(() => title.value?.focus?.({ preventScroll: true }));
</script>

<template>
    <section class="point-intro" aria-label="知识点简介">
        <div class="intro-label"><BookOpen :size="19" />知识点简介</div>
        <h1 ref="title" tabindex="-1">{{ name }}</h1>
        <p v-if="summary">{{ summary }}</p>
        <p v-else-if="prerequisites.length">
            本节从「{{ prerequisites.join("」、「") }}」出发，学习「{{ name }}」的基本概念和应用。
        </p>
        <p v-else>本节将通过 {{ total }} 道练习，帮助你理解「{{ name }}」的基本概念和应用。</p>
        <PointPortrait v-if="showPortrait" :knowledge-id="point.id" :call="call" />
        <footer>
            <span>共 {{ total }} 道练习题</span>
            <NButton secondary type="primary" size="large" :loading="openingDrill" @click="$emit('drill')">
                <template #icon><Sparkles :size="17" /></template>个人 AI 加练
            </NButton>
            <NButton type="primary" size="large" class="solid" :disabled="openingDrill" @click="$emit('begin')">
                {{ resume ? "继续练习" : "开始练习" }} <ArrowRight :size="18" />
            </NButton>
        </footer>
    </section>
</template>

<style scoped>
    .point-intro {
        width: 100%;
        max-width: 720px;
        margin-inline: auto;
        overflow-wrap: anywhere;
    }
    @media (max-width: 700px) {
        .point-intro {
            margin-block: clamp(16px, 3vh, 48px) 40px;
        }
    }
    .intro-label,
    footer {
        display: flex;
        align-items: center;
        gap: 10px;
    }
    .intro-label {
        color: var(--pine);
        font-weight: 600;
    }
    .point-intro h1 {
        margin: 18px 0;
        font-size: clamp(26px, 3vw, 36px);
        line-height: 1.4;
        outline: none;
        color: var(--ink);
    }
    .point-intro p {
        color: var(--ink);
        font-size: 18px;
        line-height: 1.95;
        white-space: pre-line;
    }
    footer {
        flex-wrap: wrap;
        margin-top: 24px;
        padding-top: 22px;
        border-top: 1px solid #dbe6df;
        color: var(--quiet);
    }
    footer > span {
        margin-right: auto;
    }
</style>
