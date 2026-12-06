<script setup>
import { ref, computed } from 'vue'
import InputText from 'primevue/inputtext'
import InputNumber from 'primevue/inputnumber'
import Button from 'primevue/button'
import Popover from 'primevue/popover'

const search = defineModel('search', { type: String, default: '' })
const selectedSections = defineModel('selectedSections', { type: Array, default: () => [] })
const recipeFrom = defineModel('recipeFrom', { type: Number, default: null })
const recipeTo = defineModel('recipeTo', { type: Number, default: null })
const onlyFavorites = defineModel('onlyFavorites', { type: Boolean, default: false })

const props = defineProps({
    totalCount: { type: Number, default: 0 },
    foundCount: { type: Number, default: 0 },
    currentCols: { type: Number, default: 4 },
    sections: { type: Array, default: () => [] }
})

const emit = defineEmits(['reset', 'columns'])

// Управление всплывающим окном с плитками разделов
const sectionPopover = ref(null)
const toggleSectionPopover = (event) => {
    sectionPopover.value.toggle(event)
}

// Переключение выбора конкретной плитки
const toggleSection = (item) => {
    const idx = selectedSections.value.indexOf(item)
    if (idx === -1) {
        selectedSections.value.push(item)
    } else {
        selectedSections.value.splice(idx, 1)
    }
}

// Проверка наличия любых активных фильтров
const hasActiveFilters = computed(() =>
    Boolean(
        search.value ||
        selectedSections.value.length > 0 ||
        recipeFrom.value !== null ||
        recipeTo.value !== null ||
        onlyFavorites.value
    )
)

const sectionSearch = ref('')

const filteredSections = computed(() => {
    const q = sectionSearch.value.toLowerCase().replace(/ё/g, 'е').trim()
    if (!q) return props.sections

    return props.sections.filter((item) =>
        item.toLowerCase().replace(/ё/g, 'е').includes(q)
    )
})
</script>

<template>
    <!-- Верхний статус-бар со статистикой -->
    <div
        class="bg-[#1c2636] border border-[#2b394e] rounded-xl px-3 py-2 mb-4 flex flex-wrap items-center justify-between gap-4 shadow-lg">
        <div class="flex items-center gap-3.5">
            <div
                class="w-10 h-10 rounded-lg bg-[#10a37f] text-white flex items-center justify-center shadow-md shadow-[#10a37f]/20">
                <i class="pi pi-book text-base"></i>
            </div>
            <div>
                <div class="flex items-center gap-2.5 flex-wrap">
                    <h1 class="text-base font-semibold text-white tracking-tight">
                        Сборник технологических карт
                    </h1>
                    <span
                        class="px-2.5 py-0.5 rounded-full text-[11px] font-mono bg-[#10a37f]/15 text-[#13b890] border border-[#10a37f]/35"
                    >
                        v2.3.10
                    </span>
                    <span
                        class="px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-[#6366f1]/15 text-[#a5b4fc] border border-[#6366f1]/35"
                    >
                        ТТК База
                    </span>
                </div>
                <p class="text-xs text-[#8a99ad] mt-0.5">
                    Управление рецептурами, закладкой сырья и КБЖУ
                </p>
            </div>
        </div>

        <!-- Плашки сводной статистики -->
        <div class="flex flex-wrap items-center gap-2.5 text-[14px]">
            <div class="flex items-center gap-2 bg-[#151e29] border border-[#2b394e] rounded-lg px-3 py-1.5">
                <span class="text-[#8a99ad]">Всего карт:</span>
                <span
                    class="px-2 py-0.5 rounded-full font-mono font-semibold bg-[#10a37f]/15 text-[#13b890] border border-[#10a37f]"
                >
                    {{ totalCount }}
                </span>
            </div>
            <div class="flex items-center gap-2 bg-[#151e29] border border-[#2b394e] rounded-lg px-3 py-1.5">
                <span class="text-[#8a99ad]">Найдено:</span>
                <span
                    class="px-2 py-0.5 rounded-full font-mono font-semibold bg-[#3b82f6]/15 text-[#60a5fa] border border-[#3b82f6]"
                >
                    {{ foundCount }}
                </span>
            </div>
            <div class="flex items-center gap-2 bg-[#151e29] border border-[#2b394e] rounded-lg px-3 py-1.5">
                <span class="text-[#8a99ad]">Разделов:</span>
                <span
                    class="px-2 py-0.5 rounded-full font-mono font-semibold bg-[#a855f7]/15 text-[#c084fc] border border-[#a855f7]"
                >
                    {{ sections.length }}
                </span>
            </div>
        </div>
    </div>

    <!-- Панель поиска и фильтров -->
    <!-- <div class="bg-[#1c2636] border border-[#2b394e] rounded-xl px-3 py-2 mb-3 shadow-md"> -->



    <!-- Всплывающая панель с плитками разделов -->
    <Popover
        ref="sectionPopover"
        @hide="sectionSearch = ''"
        class="!bg-[#1c2636] !border-[#2b394e] !rounded-xl shadow-2xl"
    >
        <div class="p-2 w-80 sm:w-160">
            <div class="flex items-center justify-between mb-2 pb-1.5 border-b border-[#2b394e]">
                <span class="text-[14px] font-medium text-[#13b890]">Выберите разделы</span>
                <Button
                    v-if="selectedSections.length"
                    @click="selectedSections = []"
                    class="h-6 text-xs px-2.5 xui-btn xui-btn-danger  cursor-pointer"
                >
                    Очистить выбор
                </button>
            </div>

            <!-- Строка поиска по разделам -->
            <div class="relative mb-2.5 h-8">
                <i class="pi pi-search absolute left-3 top-1/2 -translate-y-1/2 text-[#8a99ad] text-xs z-10"></i>
                <InputText
                    v-model="sectionSearch"
                    placeholder="Найти раздел..."
                    class="w-full h-full !pl-8 !pr-7 !py-1 text-xs xui-input"
                />
                <button
                    v-if="sectionSearch"
                    type="button"
                    @click="sectionSearch = ''"
                    class="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8a99ad] hover:text-white cursor-pointer"
                >
                    <i class="pi pi-times text-[11px]"></i>
                </button>
            </div>

            <!-- Сетка плиток -->
            <div
                v-if="filteredSections.length"
                class="flex flex-wrap gap-1.5 max-h-64 overflow-y-auto pr-1"
            >
                <button
                    v-for="item in filteredSections"
                    :key="item"
                    type="button"
                    @click="toggleSection(item)"
                    class="px-2.5 py-2 rounded-lg text-[14px] text-left transition-all border flex items-center justify-between gap-1.5 cursor-pointer"
                    :class="selectedSections.includes(item)
                        ? 'bg-[#10a37f]/20 border-[#10a37f] text-white font-medium shadow-sm'
                        : 'bg-[#151e29] border-[#2b394e] text-[#8a99ad] hover:border-[#13b890] hover:text-[#13b890]'"
                >
                    <span
                        class="truncate"
                        :title="item"
                    >{{ item }}</span>
                    <i
                        v-if="selectedSections.includes(item)"
                        class="pi pi-check text-[10px] text-[#13b890] shrink-0"
                    ></i>
                </button>
            </div>

            <!-- Заглушка, если ничего не найдено -->
            <div
                v-else
                class="py-6 text-center text-xs text-[#8a99ad]"
            >
                Разделы не найдены
            </div>
        </div>
    </Popover>







    <!-- Панель поиска и фильтров -->
    <div class="bg-[#1c2636] border border-[#2b394e] rounded-xl px-3 py-2 mb-3 shadow-md">
        <!-- Используем min-h-8 вместо жесткого h-8, чтобы на узких экранах элементы аккуратно переносились -->
        <div class="min-h-8 flex flex-wrap items-center gap-2.5">

            <!-- 1. Колонки -->
            <Button
                @click="emit('columns')"
                class="xui-btn xui-btn-slate h-8 text-xs px-2.5 shrink-0"
            >
                Колонок: {{ currentCols }}
            </Button>

            <!-- 2. Избранное -->
            <Button
                :label="onlyFavorites ? 'Избранное: Вкл' : 'Избранное: Выкл'"
                :icon="onlyFavorites ? 'pi pi-star-fill' : 'pi pi-star'"
                @click="onlyFavorites = !onlyFavorites"
                class="xui-btn h-8 text-xs px-2.5 shrink-0"
                :class="onlyFavorites ? 'xui-btn-teal' : 'xui-btn-slate'"
            />

            <!-- 3. Плиточный фильтр разделов (кнопка-триггер) -->
            <Button
                @click="toggleSectionPopover"
                class="xui-btn h-8 text-xs px-2.5 flex items-center gap-1.5 shrink-0"
                :class="selectedSections.length ? 'xui-btn-teal' : 'xui-btn-slate'"
            >
                <i class="pi pi-th-large text-xs"></i>
                <span>{{ selectedSections.length ? `Разделы (${selectedSections.length})` : 'Разделы' }}</span>
            </Button>

            <!-- 4. Компактный диапазон base_recipe_number -->
            <div class="flex items-center h-8 bg-[#151e29] border border-[#2b394e] rounded-lg px-2 gap-1.5 shrink-0">
                <span class="text-xs text-[#8a99ad] select-none">№ :</span>
                <InputNumber
                    v-model="recipeFrom"
                    placeholder="от"
                    :useGrouping="false"
                    inputClass="!w-11 !h-5.5 !py-0 !px-1.5 !text-xs !bg-[#1c2636] !border-[#2b394e] !text-white text-center rounded"
                />
                <span class="text-xs text-[#8a99ad]">—</span>
                <InputNumber
                    v-model="recipeTo"
                    placeholder="до"
                    :useGrouping="false"
                    inputClass="!w-11 !h-5.5 !py-0 !px-1.5 !text-xs !bg-[#1c2636] !border-[#2b394e] !text-white text-center rounded"
                />
            </div>

            <!-- 5. Строка текстового поиска -->
            <div class="relative flex-1 min-w-52 h-8">
                <i class="pi pi-search absolute left-3 top-1/2 -translate-y-1/2 text-[#8a99ad] text-xs z-10"></i>
                <InputText
                    v-model="search"
                    placeholder="Поиск по №, названию или сырью..."
                    class="w-full h-full !pl-8 !py-1 text-xs xui-input"
                />
            </div>

            <!-- 6. Кнопка сброса -->
            <Button
                v-if="hasActiveFilters"
                label="Сбросить"
                icon="pi pi-filter-slash"
                @click="emit('reset')"
                class="h-8 text-xs px-2.5 xui-btn xui-btn-danger shrink-0"
            />
        </div>
    </div>







    <!-- </div> -->
</template>
