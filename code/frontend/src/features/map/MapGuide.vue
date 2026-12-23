<script setup lang="ts">
    import { ref, watch } from "vue";
    import { NCollapseTransition } from "naive-ui";
    import { CircleHelp, X } from "lucide-vue-next";

    const props = defineProps<{ account: string; chapter: boolean; list: boolean; beginner: boolean; count: number }>();

    // 按账号记录引导阶段
    const open = ref(false);
    const key = "aristotle:map-guide:" + props.account;
    let seen = "";
    try {
        seen = window.localStorage.getItem(key) ?? "";
    } catch {
        /* Session only. */
    }

    function remember(stage: string) {
        seen = stage;
        try {
            window.localStorage.setItem(key, stage);
        } catch {
            /* Session only. */
        }
    }

    // 章节切换与手动开关
    watch(
        () => props.chapter,
        (chapter) => {
            open.value = props.beginner && (chapter ? seen !== "done" : !seen);
            if (open.value) remember(chapter ? "done" : "overview");
        },
        { immediate: true },
    );

    function toggle() {
        open.value = !open.value;
        if (!open.value) remember("done");
    }
</script>
<template>
    <h3>
        {{ chapter ? "知识点" : "章节目录" }} <small>{{ count }}</small>
        <button type="button" :aria-expanded="open" @click="toggle"><CircleHelp :size="15" />地图指南</button>
    </h3>
    <NCollapseTransition :show="open">
        <div class="guide-copy">
            <p v-if="chapter">
                <template v-if="!list">点旗帜查看练习，沿箭头学习。</template
                >所有先修点达标后才能解锁后续内容。练习进度显示已答题数，正确率表示答对比例。通过最终小测才计入已掌握。
            </p>
            <p v-else>浏览章节目录并选择知识点开始学习，标记显示最近学习位置。通过主导航查看学习记录。</p>
            <button type="button" aria-label="跳过引导" @click="toggle"><X :size="16" /></button>
        </div>
    </NCollapseTransition>
</template>
<style scoped>
    h3 small {
        font-weight: 400;
        color: var(--quiet);
    }
    button {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        color: var(--pine);
        font-size: 13px;
        background: none;
        border: none;
        padding: 5px;
        margin-left: auto;
    }
    button:hover {
        background: var(--mist);
        border-radius: 7px;
    }
    .guide-copy {
        background: #f2f7f2;
        display: flex;
        align-items: flex-start;
        padding: 11px 14px 11px 19px;
        gap: 6px;
        color: #365d50;
        font-size: 13px;
    }
    .guide-copy button {
        flex: none;
        padding-block: 3px;
    }
</style>
