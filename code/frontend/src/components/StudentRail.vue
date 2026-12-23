<script setup lang="ts">
    import { computed, onUnmounted, ref } from "vue";
    import { NLayoutSider, NDropdown } from "naive-ui";
    import { Map, FolderOpen, History, Layers, PanelLeftOpen, PanelLeftClose, ChevronsUpDown } from "lucide-vue-next";
    import WorkspaceTabs from "./WorkspaceTabs.vue";
    const props = defineProps<{ page: string; username: string; busy: boolean }>();
    const emit = defineEmits<{ navigate: [page: string]; logout: [] }>();
    const tabs = [
        { title: "学习地图", icon: Map },
        { title: "我的资料", icon: FolderOpen },
        { title: "学习记录", icon: History },
    ];
    const active = computed(() =>
        Math.max(
            0,
            tabs.findIndex((tab) => tab.title === props.page),
        ),
    );
    const narrow = window.matchMedia("(max-width: 700px)");
    const mobile = ref(narrow.matches);
    const collapsed = ref(window.innerWidth < 1200);
    const toggleLabel = computed(() => (collapsed.value ? "展开导航" : "收起导航"));
    function resize() {
        mobile.value = narrow.matches;
    }
    narrow.addEventListener("change", resize);
    onUnmounted(() => narrow.removeEventListener("change", resize));
</script>
<template>
    <NLayoutSider
        class="student-rail"
        content-class="rail-inner"
        :collapsed="!mobile && collapsed"
        collapse-mode="width"
        :width="mobile ? '100%' : 216"
        :collapsed-width="68"
        bordered
    >
        <a
            href="#"
            class="rail-brand"
            aria-label="Aristotle 首页"
            title="Aristotle 首页"
            @click.prevent="emit('navigate', '学习地图')"
        >
            <span class="brand-icon"><Layers :size="22" /></span><span>Aristotle 408</span>
        </a>
        <WorkspaceTabs
            id="student-nav"
            prefix="student"
            label="学习导航"
            panel="student-panel"
            :vertical="!mobile"
            :compact="!mobile && collapsed"
            :tabs="tabs"
            :active="active"
            @select="emit('navigate', tabs[$event].title)"
        />
        <button
            v-if="!mobile"
            class="rail-toggle"
            type="button"
            :aria-label="toggleLabel"
            :title="toggleLabel"
            aria-controls="student-nav"
            :aria-expanded="!collapsed"
            @click="collapsed = !collapsed"
        >
            <component :is="collapsed ? PanelLeftOpen : PanelLeftClose" :size="20" /><span>{{ toggleLabel }}</span>
        </button>
        <NDropdown
            trigger="click"
            :placement="mobile ? 'bottom-end' : 'top-start'"
            :options="[{ label: '退出登录', key: 'logout' }]"
            :node-props="() => ({ role: 'menuitem' })"
            @select="emit('logout')"
        >
            <button
                type="button"
                class="rail-account"
                aria-haspopup="menu"
                :aria-label="username + ' 的用户菜单'"
                :disabled="busy"
            >
                <span class="avatar">{{ username[0]?.toUpperCase() }}</span>
                <strong>{{ username }}</strong><ChevronsUpDown :size="16" />
            </button>
        </NDropdown>
    </NLayoutSider>
</template>
<style scoped>
    .student-rail.n-layout-sider {
        position: sticky;
        top: 0;
        align-self: flex-start;
        height: 100dvh;
        z-index: 5;
        view-transition-name: student-rail;
    }
    .student-rail :deep(.rail-inner) {
        display: flex;
        flex-direction: column;
        padding: 18px 10px 12px;
        overflow-x: hidden !important;
    }
    .rail-brand,
    .rail-toggle,
    .rail-account {
        display: flex;
        align-items: center;
        gap: 12px;
        border: 0;
        background: none;
        color: var(--quiet);
        white-space: nowrap;
        overflow: hidden;
        flex: none;
        min-height: 46px;
        border-radius: 10px;
    }
    .rail-brand {
        padding-left: 5px;
        margin-bottom: 30px;
        text-decoration: none;
        font:
            600 18px Georgia,
            serif;
        color: var(--ink);
    }
    .brand-icon {
        width: 38px;
        height: 38px;
        background: var(--pine);
        flex: none;
    }
    .rail-toggle {
        margin-top: auto;
        padding: 0 14px;
        font-size: 15px;
        gap: 14px;
    }
    .rail-toggle svg,
    .avatar {
        flex: none;
    }
    .rail-account {
        margin-top: 10px;
        padding: 0 7px;
        text-align: left;
    }
    .rail-account strong {
        font-size: 14px;
        color: var(--ink);
        margin-right: auto;
        text-overflow: ellipsis;
        overflow: hidden;
    }
    .rail-account svg {
        flex: none;
    }
    .avatar {
        background: #dceee3;
        color: var(--pine);
        font-weight: 700;
    }
    .rail-toggle:hover,
    .rail-account:hover {
        background: #eff5f0;
        color: var(--pine);
    }
    @media (max-width: 700px) {
        .student-rail.n-layout-sider {
            position: relative;
            height: auto;
            border-bottom: 1px solid var(--edge);
        }
        .student-rail :deep(.rail-inner) {
            flex-direction: row;
            padding: 0 10px;
            align-items: center;
            justify-content: space-between;
            gap: 6px;
        }
        .rail-account,
        .rail-brand {
            margin: 0;
            padding: 0;
            min-height: 54px;
        }
        .rail-brand > span:last-child,
        .rail-account strong,
        .rail-account svg {
            display: none;
        }
        .brand-icon {
            width: 32px;
            height: 32px;
            border-radius: 9px;
        }
        #student-nav {
            width: auto;
        }
    }
    @media (max-width: 355px) {
        .rail-brand {
            display: none;
        }
    }
    @media (prefers-reduced-motion: reduce) {
        .student-rail.n-layout-sider {
            transition: none;
            view-transition-name: none;
        }
    }
</style>
