<script setup lang="ts">
    import { ref, watch, onMounted, onBeforeUnmount } from "vue";
    import { Plus, Minus, LocateFixed } from "lucide-vue-next";

    type Region = { id: string; title: string; description?: string };
    const props = defineProps<{
        visible: boolean;
        subjectId: string;
        edges: string[][];
        overview?: boolean;
        nodes: (Region & { type?: string; locked?: boolean; color?: string })[];
        regions: Region[];
        preload: { id: string; regions: Region[] }[];
        recommendation?: { id: string; label: string };
        focusRegion?: string;
        selected?: string;
    }>();

    const emit = defineEmits<{ select: [id: string] }>();

    // 地图消息同步
    const frame = ref<HTMLIFrameElement | null>(null);
    let lastView = "";

    function subjectInput(id: string, regions: Region[]) {
        return {
            seed: `408-${id}`,
            regions: regions.map((n) => ({ id: n.id, label: n.title, type: "章节区域", description: n.description })),
        };
    }

    function sync() {
        const target = frame.value?.contentWindow;
        if (!props.visible || !target) return;
        const nodes = props.nodes.map((n) => ({
            id: n.id,
            label: n.title,
            type: n.type || "知识点",
            description: n.description,
            locked: n.locked === true,
            color: n.color,
        }));
        const message = {
            type: "aristotle-knowledge-map",
            selected: props.selected,
            recommendation: props.recommendation,
            overview: props.overview,
            focusRegion: props.focusRegion,
            ...subjectInput(props.subjectId, props.regions),
            preload: props.preload.map((s) => subjectInput(s.id, s.regions)),
            graph: { nodes, edges: props.edges },
        };
        const key = JSON.stringify(message);
        if (lastView === key) return;
        lastView = key;
        target.postMessage(message, window.location.origin);
    }

    function frameLoaded() {
        lastView = "";
        sync();
    }

    // 视野控制与节点选择
    function adjust(action: "in" | "out" | "reset") {
        frame.value?.contentWindow?.postMessage({ type: "aristotle-viewport", action }, window.location.origin);
    }

    function receive(event: MessageEvent) {
        if (event.origin !== window.location.origin || event.source !== frame.value?.contentWindow) return;
        if (event.data?.type === "knowledge-map-node-selected" && props.nodes.some((n) => n.id === event.data.id))
            emit("select", event.data.id);
    }

    // 地图更新与事件监听
    watch(
        () => [
            props.visible,
            props.recommendation,
            props.subjectId,
            props.selected,
            props.focusRegion,
            props.nodes,
            props.edges,
            props.regions,
            props.preload,
        ],
        sync,
        { flush: "post" },
    );

    onMounted(() => window.addEventListener("message", receive));

    onBeforeUnmount(() => window.removeEventListener("message", receive));
</script>
<template>
    <div class="atlas-frame">
        <span class="atlas-compass" aria-hidden="true">N<br />◇<br />│</span
        ><iframe
            ref="frame"
            src="/knowledge-map-prototype.html?embedded=1"
            title="科目随机地形知识地图"
            @load="frameLoaded"
        />
        <div class="map-tools">
            <button type="button" aria-label="放大地图" @click="adjust('in')"><Plus :size="17" /></button>
            <button type="button" aria-label="缩小地图" @click="adjust('out')"><Minus :size="17" /></button>
            <button type="button" aria-label="恢复地图视野" @click="adjust('reset')"><LocateFixed :size="17" /></button>
        </div>
        <span v-if="overview" class="atlas-hint">点选章节 · 拖动探索</span>
    </div>
</template>
<style scoped>
    .atlas-frame {
        position: relative;
        border-radius: 18px;
        overflow: hidden;
        border: 1px solid #d8d0b9;
        box-shadow: 0 8px 30px #173e4b14;
    }
    .atlas-compass {
        position: absolute;
        right: 24px;
        top: 22px;
        color: #eee4c5;
        text-align: center;
        font:
            18px Georgia,
            serif;
        pointer-events: none;
    }
    .atlas-hint {
        position: absolute;
        right: 18px;
        bottom: 20px;
        font-size: 11px;
        letter-spacing: 0.1em;
        color: #f2ead2;
        background: #173e4bbd;
        padding: 8px 12px;
        border-radius: 20px;
        pointer-events: none;
    }
    iframe {
        display: block;
        width: 100%;
        height: 100%;
        border: 0;
        border-radius: 16px;
        background: #e6e9dc;
    }
    @media (max-width: 1050px) {
        iframe {
            height: clamp(360px, 49vh, 580px);
        }
    }
    @media (max-width: 700px) {
        iframe {
            height: 248px;
        }
    }
    .map-tools {
        position: absolute;
        left: 12px;
        bottom: 12px;
        background: white;
        display: flex;
        border-radius: 10px;
        box-shadow: 0 1px 7px #172e2540;
    }
    .map-tools button {
        display: grid;
        place-items: center;
        color: #174a37;
        border: 0;
        background: none;
        width: 38px;
        height: 38px;
        cursor: pointer;
    }
    .map-tools button:hover {
        background: #174a3714;
    }
    @media (max-width: 700px) {
        .atlas-hint {
            bottom: 14px;
            right: 10px;
            padding: 6px;
            font-size: 10px;
            letter-spacing: 0;
        }
        .atlas-compass {
            display: none;
        }
    }
</style>
