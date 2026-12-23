<script setup lang="ts">
    import { computed, onMounted, onBeforeUnmount, ref, watch } from "vue";
    import { NButton, NInput } from "naive-ui";
    import { Layers, ArrowRight } from "lucide-vue-next";

    const props = defineProps<{ loading: boolean; deadlines: ReadonlyMap<string, number> }>();
    const emit = defineEmits<{
        login: [username: string, password: string];
        register: [username: string, password: string];
        clearError: [];
    }>();

    // 登录与注册页面切换
    const registering = ref(location.hash === "#register");
    const newName = ref("");
    const newPassword = ref("");
    const confirmation = ref("");
    const validation = ref("");

    function selectForm(showRegistration: boolean) {
        if (registering.value === showRegistration) return;
        registering.value = showRegistration;
        newPassword.value = confirmation.value = validation.value = "";
        emit("clearError");
    }

    function changePage() {
        selectForm(location.hash === "#register");
    }

    onMounted(() => window.addEventListener("hashchange", changePage));

    onBeforeUnmount(() => window.removeEventListener("hashchange", changePage));

    // 注册校验与提交
    const registrationError = computed(() => {
        if (!/^[\p{L}0-9_-]{2,32}$/u.test(newName.value.trim()))
            return "账号需为 2–32 个字，可用汉字、字母、数字、下划线或短横线。";
        const length = Array.from(newPassword.value).length;
        if (length < 8 || length > 200) return "密码长度需为 8–200 个字符。";
        if (newPassword.value !== confirmation.value) return "两次输入的密码不一致。";
        return "";
    });

    function register() {
        validation.value = registrationError.value;
        if (!validation.value) emit("register", newName.value.trim(), newPassword.value);
    }

    // 登录表单
    const localDemo = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
    const username = ref(localDemo ? "student1" : "");
    const password = ref(localDemo ? "demo-password" : "");
    const remaining = ref(0);
    watch(
        () => props.deadlines.get(username.value.trim()),
        (deadline, _, cleanup) => {
            let timer: ReturnType<typeof setTimeout>;
            function tick() {
                remaining.value = Math.max(0, Math.ceil(((deadline ?? 0) - Date.now()) / 1000));
                if (remaining.value) timer = setTimeout(tick, 1000);
            }
            tick();
            cleanup(() => clearTimeout(timer));
        },
        { immediate: true },
    );
</script>

<template>
    <main class="login-layout">
        <section class="login-intro">
            <div class="brand">
                <span class="brand-icon"><Layers :size="23" /></span><span>Aristotle 408</span>
            </div>
        </section>
        <section class="panel login-card">
            <template v-if="registering">
                <h2>注册学生账号</h2>
                <form @submit.prevent="register" @input="validation = ''">
                    <label class="field"
                        >账号<NInput
                            v-model:value="newName"
                            name="username"
                            :input-props="{ 'aria-label': '账号' }"
                            autocomplete="username"
                            :disabled="loading"
                            placeholder="2–32 个字，可用汉字、字母、数字、_ 或 -"
                    /></label>
                    <label class="field"
                        >密码<NInput
                            v-model:value="newPassword"
                            name="password"
                            :input-props="{ 'aria-label': '密码' }"
                            type="password"
                            autocomplete="new-password"
                            show-password-on="click"
                            :disabled="loading"
                            placeholder="8–200 个字符"
                    /></label>
                    <label class="field"
                        >确认密码<NInput
                            v-model:value="confirmation"
                            name="confirmation"
                            :input-props="{ 'aria-label': '确认密码' }"
                            type="password"
                            autocomplete="new-password"
                            :disabled="loading"
                            placeholder="再次输入密码"
                    /></label>
                    <p v-if="validation" role="alert">{{ validation }}</p>
                    <NButton attr-type="submit" type="primary" size="large" block :loading="loading"
                        >注册并进入学习空间</NButton
                    >
                </form>
                <p><a href="#login" @click="selectForm(false)">已有账号，去登录</a></p>
            </template>
            <template v-else>
                <h2>进入学习空间</h2>
                <form @submit.prevent="!remaining && emit('login', username.trim(), password)">
                    <label class="field"
                        >账号<NInput
                            v-model:value="username"
                            name="username"
                            :input-props="{ 'aria-label': '账号' }"
                            autocomplete="username"
                            :disabled="loading"
                            placeholder="请输入账号"
                    /></label>
                    <label class="field"
                        >密码<NInput
                            v-model:value="password"
                            name="password"
                            :input-props="{ 'aria-label': '密码' }"
                            type="password"
                            autocomplete="current-password"
                            show-password-on="click"
                            :disabled="loading"
                            placeholder="请输入密码"
                    /></label>
                    <p v-if="remaining" role="status">登录尝试过多，请在 {{ remaining }} 秒后重试。</p>
                    <NButton
                        attr-type="submit"
                        type="primary"
                        size="large"
                        block
                        :loading="loading"
                        :disabled="!!remaining || !username.trim() || !password"
                        >进入学习空间<template #icon><ArrowRight :size="17" /></template
                    ></NButton>
                </form>
                <p><a href="#register" @click="selectForm(true)">注册学生账号</a></p>
                <div v-if="localDemo" class="login-demo">
                    <p class="muted">本地演示账号 · 密码 demo-password</p>
                    <div class="actions">
                        <NButton size="small" secondary :disabled="loading" @click="username = 'student1'"
                            >学生一</NButton
                        ><NButton size="small" secondary :disabled="loading" @click="username = 'student2'"
                            >学生二</NButton
                        ><NButton size="small" quaternary :disabled="loading" @click="username = 'editor'"
                            >内容维护者</NButton
                        >
                        <NButton size="small" quaternary :disabled="loading" @click="username = 'admin'"
                            >系统管理员</NButton
                        >
                    </div>
                </div>
            </template>
        </section>
    </main>
</template>

<style scoped>
    .brand > span:last-child {
        white-space: nowrap;
    }
    .brand-icon {
        flex-shrink: 0;
    }
</style>
