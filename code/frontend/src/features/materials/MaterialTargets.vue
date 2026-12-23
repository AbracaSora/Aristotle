<script setup lang="ts">
    import { computed, ref } from "vue";
    import { NTree, NTreeSelect } from "naive-ui";
    import { targetTree, type Catalog } from "./materials";
    const props = defineProps<{ catalog: Catalog; disabled: boolean; inline?: boolean }>();
    const menuOpen = ref(false);
    const pattern = ref("");
    const targets = defineModel<string[]>({ required: true });
    const tree = computed(() => targetTree(props.catalog));
</script>
<template>
    <div class="mat-field" @keydown.esc.capture="menuOpen && $event.preventDefault()">
        <span>关联章节与知识点</span>
        <template v-if="inline">
            <input v-model="pattern" type="search" aria-label="搜索章节或知识点" placeholder="搜索章节或知识点" />
            <NTree
                class="choices"
                checkable
                default-expand-all
                :cascade="false"
                :selectable="false"
                :pattern="pattern"
                :data="tree"
                :disabled="disabled"
                :checked-keys="targets"
                @update:checked-keys="targets = $event.map(String)"
            />
        </template>
        <NTreeSelect
            v-else
            to="#import-editor"
            @update:show="menuOpen = $event"
            :value="targets"
            multiple
            checkable
            filterable
            clearable
            :cascade="false"
            :options="tree"
            :disabled="disabled"
            placeholder="搜索章节或知识点，可多选"
            @update:value="targets = $event ?? []"
        />
        <span class="mat-hint">至少选一项。勾选整章即可覆盖章内所有知识点。</span>
    </div>
</template>
<style scoped>
    .choices {
        max-height: 35dvh;
        overflow: auto;
        font-weight: 400;
    }
</style>
