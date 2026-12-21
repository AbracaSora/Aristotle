<script setup lang="ts">
    import { ref, watch } from "vue";
    import type { CourseCall } from "../map/course";
    import type { Catalog } from "./materials";
    const props = defineProps<{ call: CourseCall; catalog: Catalog; revision: number }>();
    const emit = defineEmits<{ changed: [] }>();
    const scope = ref(""),
        query = ref(""),
        mode = ref("keyword"),
        external = ref(false),
        consent = ref(false),
        error = ref(""),
        busy = ref(false);
    const hits = ref<{ id: string; text: string; location?: string }[]>([]),
        selected = ref<string[]>([]);
    watch(
        [scope, query, mode, selected],
        () => {
            consent.value = false;
            external.value = false;
        },
        { deep: true },
    );
    watch(
        () => props.revision,
        () => {
            hits.value = [];
            selected.value = [];
            consent.value = false;
            external.value = false;
        },
    );
    async function search() {
        busy.value = true;
        error.value = "";
        try {
            if (mode.value !== "keyword" && !external.value) throw new Error("请明确允许本次查询外发");
            hits.value = (
                await props.call<{ items: typeof hits.value }>("/retrieval/search", "POST", {
                    knowledge_id: scope.value || null,
                    query: query.value,
                    mode: mode.value,
                    allow_external_query: mode.value !== "keyword" && external.value,
                    limit: 6,
                })
            ).items;
            selected.value = [];
            external.value = false;
        } catch (e) {
            error.value = String(e);
        } finally {
            busy.value = false;
        }
    }
    async function explain() {
        busy.value = true;
        error.value = "";
        try {
            if (!scope.value || !consent.value || !selected.value.length || selected.value.length > 6)
                throw new Error("请选择范围、1～6 条来源并允许本次问答外发");
            await props.call("/explanations", "POST", {
                knowledge_id: scope.value,
                query: query.value,
                source_keys: selected.value,
                allow_external: true,
            });
            consent.value = false;
            emit("changed");
        } catch (e) {
            error.value = String(e);
        } finally {
            busy.value = false;
        }
    }
</script>
<template>
    <section>
        <h2>检索与问答</h2>
        <p role="alert" v-if="error">{{ error }}</p>
        <select
            v-model="scope"
            aria-label="检索范围"
            @change="
                hits = [];
                selected = [];
            "
        >
            <option value="">全部（仅检索）</option>
            <option v-for="(c, id) in catalog.chapters" :key="id" :value="'chapter:' + id">{{ c.name }}</option>
            <option v-for="(name, id) in catalog.points" :key="id" :value="id">{{ name }}</option></select
        ><input v-model="query" maxlength="500" aria-label="问题或关键词" /><select
            v-model="mode"
            aria-label="检索方式"
        >
            <option value="keyword">本地关键词</option>
            <option value="semantic">语义</option>
            <option value="hybrid">混合</option></select
        ><label v-if="mode !== 'keyword'"><input v-model="external" type="checkbox" />允许本次查询发送至向量服务</label
        ><button :disabled="busy" @click="search">检索</button
        ><label v-for="hit in hits" :key="hit.id"
            ><input type="checkbox" v-model="selected" :value="hit.id" />{{ hit.location }} {{ hit.text }}</label
        ><label><input v-model="consent" type="checkbox" />允许本次问题与所选已授权资料发送给问答模型</label
        ><button :disabled="busy || !consent || !selected.length || !scope" @click="explain">生成问答</button>
        <p>私人资料仍须逐份授予问答许可。问答结果在任务区刷新查看。</p>
    </section>
</template>
<style scoped>
    label {
        display: block;
        margin: 10px 0;
    }
    button,
    input,
    select {
        padding: 8px;
        margin: 4px;
        max-width: 100%;
    }
</style>
