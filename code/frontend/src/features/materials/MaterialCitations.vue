<script setup lang="ts">
    import { computed } from "vue";
    const props = defineProps<{ labels: string[]; result: Record<string, unknown> }>();
    const passages = computed(() => citedPassages(props.result));
    function citedPassages(r: Record<string, unknown>) {
        if (!Array.isArray(r.citations) || !Array.isArray(r.sources)) return [];
        const sources = new Map(r.sources.map((item) => [item?.id, item]));
        return r.citations.map((id) => {
            const source = sources.get(id);
            return {
                title: source?.title,
                location: source?.location,
                text: typeof source?.text === "string" ? source.text : "",
            };
        });
    }
</script>
<template>
    <div v-for="(ref, i) in labels" :key="i">
        <details v-if="passages[i]?.text || passages[i]?.location" class="passage">
            <summary>
                出处 {{ i + 1 }} · {{ passages[i].title || ref }}
                <span class="mat-hint">{{ passages[i].text ? "查看引用原文" : "查看出处详情" }}</span>
            </summary>
            <div v-if="passages[i].location" class="mat-hint location">{{ passages[i].location }}</div>
            <p v-if="passages[i].text" class="mat-copy">{{ passages[i].text }}</p>
        </details>
        <p v-else>出处 {{ i + 1 }} · {{ ref }}</p>
    </div>
</template>
<style scoped>
    .passage summary {
        display: list-item;
        cursor: pointer;
        overflow-wrap: anywhere;
    }
    .passage summary span {
        display: inline-block;
        margin-inline-start: 6px;
        white-space: nowrap;
    }
    .location {
        margin-top: 8px;
        overflow-wrap: anywhere;
    }
</style>
