<script setup lang="ts">
    import { computed, ref } from "vue";
    import { NDropdown, NModal } from "naive-ui";
    import { Search, Ellipsis, FileText, X } from "lucide-vue-next";
    import MaterialTargets from "./MaterialTargets.vue";
    import { subjectGroups, matchesChapter, targetNames, purposes, permissionInfo } from "./materials";
    import type { Material, Catalog, Purpose } from "./materials";
    const props = defineProps<{
        materials: Material[];
        catalog: Catalog;
        busy: boolean;
        removing: boolean;
        error: string;
    }>();
    const emit = defineEmits<{
        remove: [material: Material];
        consent: [material: Material, purpose: Purpose, event: Event];
        save: [id: string, targets: string[]];
    }>();
    const query = ref("");
    const chapter = ref("");
    const groups = computed(() => subjectGroups(props.catalog));
    const scope = computed(() => {
        if (!chapter.value.startsWith("subject:")) return [chapter.value];
        return groups.value.get(chapter.value.slice(8)) ?? [];
    });
    const editing = defineModel<string>("editing", { required: true });
    const view = ref("read");
    const headings: Record<string, string> = { grant: "使用授权", edit: "修改关联", remove: "删除资料" };
    const fragments = ref(false);
    const current = computed(() => rows.value.find((row) => row.m.id === editing.value));
    const editTargets = ref<string[]>([]);
    const rows = computed(() => props.materials.map((m) => ({ m, names: targetNames(m, props.catalog) })));
    const filtered = computed(() => {
        const needle = query.value.trim().toLowerCase();
        return rows.value.filter(({ m, names }) => {
            if (!scope.value.some((id) => matchesChapter(m, id, props.catalog))) return false;
            return !needle || [m.title, ...names, m.text].some((v) => v.toLowerCase().includes(needle));
        });
    });
    function menu(m: Material) {
        return [
            { label: "查看原文", key: "read" },
            { label: "使用授权", key: "grant" },
            ...(m.targets?.length ? [{ label: "修改关联", key: "edit" }] : []),
            { label: "删除资料", key: "remove" },
        ];
    }
    function manage(key: string, m: Material) {
        view.value = key;
        fragments.value = false;
        editing.value = m.id;
        editTargets.value = [...(m.targets ?? [])];
    }
</script>
<template>
    <section class="mat-stack">
        <div class="filters">
            <label class="mat-field find">
                <Search :size="18" aria-hidden="true" />
                <input type="search" v-model="query" placeholder="搜索标题、正文或关联内容" aria-label="搜索资料" />
            </label>
            <label class="mat-field">
                <select v-model="chapter" aria-label="按章节筛选">
                    <option value="">全部学科与章节</option>
                    <optgroup v-if="groups.size" label="学科">
                        <option v-for="name in groups.keys()" :key="name" :value="'subject:' + name">{{ name }}</option>
                    </optgroup>
                    <optgroup label="章节">
                        <option v-for="(c, id) in catalog.chapters" :key="id" :value="id">{{ c.name }}</option>
                    </optgroup>
                </select>
            </label>
        </div>
        <div v-if="query || chapter" class="mat-row">
            <span role="status">找到 {{ filtered.length }} 份资料</span>
            <button
                type="button"
                class="mat-link"
                @click="
                    query = '';
                    chapter = '';
                "
            >
                清除筛选
            </button>
        </div>
        <div>
            <article v-for="{ m, names } in filtered" :key="m.id">
                <button
                    class="open-note"
                    type="button"
                    aria-haspopup="dialog"
                    :aria-label="'阅读 ' + m.title"
                    @click="manage('read', m)"
                >
                    <FileText :size="19" aria-hidden="true" />
                    <strong :title="m.title">{{ m.title }}</strong>
                    <span class="tags" :title="names.join('、')"
                        >{{ names[0] || "历史资料" }}{{ names.length > 1 ? " 等 " + names.length + " 项" : "" }}</span
                    >
                </button>
                <NDropdown trigger="click" :options="menu(m)" @select="manage($event, m)">
                    <button class="mat-link more" type="button" :aria-label="m.title + '的更多操作'" :disabled="busy">
                        <Ellipsis :size="20" />
                    </button>
                </NDropdown>
            </article>
            <p v-if="!filtered.length" class="mat-hint">没有匹配的资料，试试其他关键词或章节。</p>
        </div>
        <NModal
            to=".materials"
            :show="!!current"
            :mask-closable="!removing"
            :close-on-esc="!removing"
            @update:show="!$event && (editing = '')"
        >
            <section
                v-if="current"
                class="sheet"
                :class="{ reading: view === 'read' }"
                aria-labelledby="material-heading"
                role="dialog"
                aria-modal="true"
            >
                <header>
                    <h2 id="material-heading">{{ headings[view] ?? current.m.title }}</h2>
                    <button
                        class="mat-link more"
                        type="button"
                        aria-label="关闭"
                        :disabled="removing"
                        @click="editing = ''"
                    >
                        <X :size="20" />
                    </button>
                </header>
                <p v-if="view !== 'remove'" class="mat-hint context">
                    {{ view === "read" ? current.names.join("、") : current.m.title }}
                </p>
                <template v-if="view === 'read'">
                    <div class="views" role="group" aria-label="阅读方式">
                        <button type="button" :aria-pressed="!fragments" @click="fragments = false">原文</button>
                        <button type="button" :aria-pressed="fragments" @click="fragments = true">
                            片段 · {{ current.m.chunks.length }}
                        </button>
                    </div>
                    <div :key="String(fragments)" class="reader" tabindex="0">
                        <p v-if="!fragments">{{ current.m.text }}</p>
                        <p v-else-if="!current.m.chunks.length" class="mat-hint">这份资料没有独立片段。</p>
                        <template v-else>
                            <div class="chunk" v-for="(c, i) in current.m.chunks" :key="c.id">
                                <strong class="mat-hint">{{ c.location || "片段 " + (i + 1) }}</strong>
                                <p>{{ c.text }}</p>
                            </div>
                        </template>
                    </div>
                </template>
                <div v-else-if="view === 'remove'" class="mat-stack deletion">
                    <p>
                        确定删除「<strong>{{ current.m.title }}</strong
                        >」吗？资料原文和相关索引将一并清除，删除后无法恢复。
                    </p>
                    <div class="mat-actions">
                        <button type="button" class="mat-btn" :disabled="removing" @click="editing = ''">取消</button>
                        <button
                            type="button"
                            class="mat-btn confirm-delete"
                            :disabled="busy"
                            @click="emit('remove', current.m)"
                        >
                            {{ removing ? "正在删除…" : "确认删除" }}
                        </button>
                    </div>
                </div>
                <div v-else-if="view === 'edit'" class="mat-stack">
                    <MaterialTargets v-model="editTargets" inline :catalog="catalog" :disabled="busy" />
                    <p class="mat-hint">修改关联会撤销三项授权，并清除索引与解释。</p>
                    <div class="mat-actions">
                        <button
                            class="mat-btn primary"
                            type="button"
                            :disabled="busy || !editTargets.length"
                            @click="emit('save', current.m.id, editTargets)"
                        >
                            保存关联并撤销许可
                        </button>
                        <button class="mat-link" type="button" @click="editing = ''">取消</button>
                    </div>
                </div>
                <div v-else class="mat-stack">
                    <label v-for="p in purposes" :key="p" class="mat-check" :title="permissionInfo[p].help">
                        <input
                            type="checkbox"
                            :aria-description="permissionInfo[p].help"
                            :checked="current.m[`${p}_allowed`]"
                            :disabled="busy"
                            @change="emit('consent', current.m, p, $event)"
                        />
                        {{ permissionInfo[p].name }}
                    </label>
                    <p class="mat-hint">更改后自动保存。</p>
                </div>
                <p v-if="error" role="alert">{{ error }}</p>
            </section>
        </NModal>
    </section>
</template>
<style scoped>
    .filters {
        display: grid;
        grid-template-columns: minmax(0, 1fr) minmax(210px, 32%);
        gap: 16px;
    }
    .find {
        position: relative;
    }
    .find svg {
        position: absolute;
        top: 13px;
        left: 14px;
        color: var(--quiet);
    }
    .materials .find input {
        padding-left: 42px;
    }

    article {
        display: flex;
        align-items: center;
        border-bottom: 1px solid var(--edge);
        gap: 12px;
    }
    article:first-child {
        border-top: 1px solid var(--edge);
    }
    .open-note {
        display: grid;
        grid-template-columns: auto minmax(0, 1fr) minmax(0, 36%);
        align-items: center;
        gap: 12px;
        flex: 1;
        min-width: 0;
        text-align: left;
        padding: 18px 0;
        color: var(--ink);
        background: transparent;
        border: 0;
    }
    .open-note svg {
        color: var(--pine);
    }
    .open-note :is(strong, span) {
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .open-note strong {
        font-weight: 600;
    }
    .open-note:hover strong {
        color: var(--pine);
        text-decoration: underline;
    }
    .tags {
        font-size: 14px;
        color: var(--quiet);
    }
    .more {
        width: 40px;
        height: 40px;
        flex: none;
        justify-content: center;
    }
    .more:hover {
        background: var(--mist);
        border-radius: 8px;
    }
    .sheet {
        width: min(480px, 94vw);
        max-height: 90dvh;
        overflow: auto;
        padding: 24px 28px;
        background: var(--paper);
        color: var(--ink);
        border-radius: 16px;
        box-shadow: 0 16px 64px #05271d29;
        overflow-wrap: anywhere;
    }
    .deletion {
        margin-top: 12px;
        gap: 24px;
    }
    .deletion .mat-actions {
        justify-content: flex-end;
        gap: 12px;
    }
    .deletion .confirm-delete {
        background: #ab372c;
        border-color: #ab372c;
        color: white;
    }
    .deletion .confirm-delete:hover:enabled {
        background: #8f291f;
    }
    .sheet.reading {
        width: min(760px, 94vw);
        padding: 28px 40px 36px;
        display: flex;
        flex-direction: column;
    }
    header,
    .views {
        flex: none;
        display: flex;
        align-items: center;
        gap: 20px;
        justify-content: space-between;
    }
    header h2 {
        max-height: 14dvh;
        overflow: auto;
    }
    .sheet .context {
        flex: none;
        margin: 4px 0 20px;
        max-height: 10dvh;
        overflow: auto;
    }
    .views {
        justify-content: flex-start;
        border-bottom: 1px solid var(--edge);
    }
    .views button {
        background: none;
        border: 0;
        border-bottom: 2px solid transparent;
        padding: 8px 2px;
        color: var(--quiet);
        font-size: 15px;
    }
    .views [aria-pressed="true"] {
        color: var(--pine);
        border-color: currentColor;
        font-weight: 600;
    }
    .reader {
        overflow: auto;
        overscroll-behavior: contain;
        min-height: 12dvh;
        padding-top: 22px;
        font-size: 17px;
        line-height: 1.95;
    }
    .reader p {
        white-space: pre-wrap;
    }
    .chunk + .chunk {
        margin-top: 22px;
    }
    .chunk strong {
        color: var(--pine);
        font-weight: 600;
    }
    @media (max-width: 640px) {
        .filters {
            grid-template-columns: minmax(0, 1fr);
            gap: 10px;
        }
        .open-note {
            grid-template-columns: auto minmax(0, 1fr);
            gap: 2px 10px;
            padding: 14px 0;
        }
        .tags {
            grid-column: 2;
        }
        .sheet,
        .sheet.reading {
            padding: 18px 20px 24px;
        }
        .sheet.reading {
            width: 100vw;
            height: 100dvh;
            max-height: 100dvh;
            border-radius: 0;
        }
        .reader {
            font-size: 16px;
        }
    }
</style>
