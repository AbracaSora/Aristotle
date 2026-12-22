<script setup lang="ts">
    import { computed, ref } from "vue";
    import { NEmpty } from "naive-ui";
    import { ChevronDown, BookOpen } from "lucide-vue-next";
    import type { SourceHit } from "./materials";
    const props = defineProps<{ hits: SourceHit[]; all: boolean; busy: boolean }>();
    const selected = defineModel<string[]>({ required: true });
    const filter = ref("all");
    const visible = computed(() =>
        props.hits.filter((hit) => filter.value === "all" || hit.source_type === filter.value),
    );
</script>
<template>
    <section class="source-panel mat-stack" aria-label="检索来源">
        <div class="mat-row">
            <h2>
                <BookOpen :size="19" />{{ all ? "检索结果" : "选择来源" }}
                <span v-if="!all" class="mat-hint" role="status">已选 {{ selected.length }} 条</span>
            </h2>
            <label v-if="hits.length" class="filter">
                <select v-model="filter" aria-label="筛选本次检索来源" :disabled="busy" @change="selected = []">
                    <option value="all">全部来源（{{ hits.length }}）</option>
                    <option value="personal">我的资料</option>
                    <option value="public">公共资料</option>
                </select>
                <ChevronDown :size="14" aria-hidden="true" />
            </label>
        </div>
        <NEmpty
            v-if="!visible.length"
            :description="hits.length ? '本次结果没有此类来源' : '没有找到相关资料，试试其他关键词或范围'"
        />
        <template v-else>
            <p v-if="all" class="mat-hint">选择章节或知识点后重新查找，即可根据资料提问。</p>
            <p v-else class="mat-hint">
                可选 1～6 条，切换筛选会清空选择。<span v-if="visible.some((hit) => !hit.external_processing_allowed)"
                    >未授权资料仅供阅读，可在资料库开启问答授权。</span
                >
            </p>
            <label v-for="hit in visible" :key="hit.id" class="mat-check hit">
                <input
                    v-if="!all"
                    type="checkbox"
                    v-model="selected"
                    :value="hit.id"
                    :disabled="
                        busy || !hit.external_processing_allowed || (selected.length >= 6 && !selected.includes(hit.id))
                    "
                />
                <span>
                    <strong>{{ hit.title }}</strong>
                    <span v-if="!all && !hit.external_processing_allowed" class="mat-hint"> · 未授权问答</span>
                    <span class="snippet">{{ hit.text }}</span>
                </span>
            </label>
        </template>
    </section>
</template>
<style scoped>
    .source-panel h2 {
        font-size: 18px;
        color: var(--pine);
    }
    .filter {
        position: relative;
    }
    .filter select {
        appearance: none;
        background: none;
        border: 0;
        cursor: pointer;
        color: var(--pine);
        font-size: 14px;
        padding: 7px 22px 7px 0;
    }
    .filter svg {
        position: absolute;
        top: 50%;
        right: 2px;
        transform: translateY(-50%);
        pointer-events: none;
    }
    .hit {
        padding-top: 14px;
        border-top: 1px solid var(--edge);
    }
    .hit:has(:checked) strong {
        color: var(--pine);
    }
    .hit:not(:has(input)) {
        cursor: text;
    }
    .hit:has(:disabled) {
        cursor: default;
    }
    .snippet {
        display: block;
        white-space: pre-wrap;
        margin-top: 5px;
        overflow-wrap: anywhere;
        line-height: 1.75;
        color: #374f46;
    }
</style>
