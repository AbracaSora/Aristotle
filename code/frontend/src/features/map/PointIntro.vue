<script setup lang="ts">
    import { onMounted, ref } from "vue";
    import { NButton } from "naive-ui";
    import { ArrowRight, BookOpen } from "lucide-vue-next";
    import type { CoursePoint } from "./course";
    import introductions from "./pointIntros.json";

    const props = defineProps<{ point: CoursePoint; total: number; prerequisites: string[] }>();
    defineEmits<{ begin: [] }>();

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
        <footer>
            <span>共 {{ total }} 道练习题</span>
            <NButton type="primary" size="large" class="solid" @click="$emit('begin')">
                开始练习 <ArrowRight :size="18" />
            </NButton>
        </footer>
    </section>
</template>

<style scoped>
    .point-intro {
        max-width: 640px;
        margin: clamp(48px, 14vh, 150px) auto 40px;
        overflow-wrap: anywhere;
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
        justify-content: space-between;
        margin-top: 36px;
        padding-top: 22px;
        border-top: 1px solid #dbe6df;
        color: var(--quiet);
    }
</style>
