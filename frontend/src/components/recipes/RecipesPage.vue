<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRecipes } from '@/composables/useRecipes'

import RecipesHeader from './RecipesHeader.vue'
import RecipeCard from './RecipeCard.vue'
import RecipeDetailModal from './modals/RecipeDetailModal.vue'

const {
    recipes,
    search,
    selectedSections,
    recipeFrom,
    recipeTo,
    onlyFavorites,
    activeRecipe,
    linkedRecipe,
    sections,
    filteredRecipes,
    loadRecipes,
    resetFilters,
    toggleFavorite
} = useRecipes()

const recipeStack = ref([])

function openRecipe(recipe) {
    if (!recipe) return
    // Не дублируем ту же самую ТТК, если она уже сверху
    const top = recipeStack.value[recipeStack.value.length - 1]
    if (top?.id === recipe.id) return

    recipeStack.value.push(recipe)
}

function handleOpenLinkedRecipe(code) {
    const cleanCode = String(code).trim()
    const found = recipes.value.find(
        r => r.ttk_code == cleanCode
    )

    if (!found) {
        alert(`Рецепт с номером ТТК № ${cleanCode} не найден.`)
        return
    }

    openRecipe(found)
}

function handleUpdateStackRecipe(index, value) {
    // Когда RecipeDetailModal вызывает close(), он ставит recipe.value = null
    if (!value) {
        recipeStack.value.splice(index, 1)
    } else {
        recipeStack.value[index] = value
    }
}


// Количество карточек, отрисованных за один раз
const BATCH_SIZE = 36
const visibleCount = ref(BATCH_SIZE)
const sentinelRef = ref(null)
let observer = null


// Доступные варианты колонок
const columnOptions = [3, 2, 4]
const STORAGE_KEY = 'grid-columns-count'
const savedCols = Number(localStorage.getItem(STORAGE_KEY))

const gridClassesMap = {
    1: 'grid-cols-1',
    2: 'grid-cols-1 auto-rows-[360px] sm:grid-cols-2',
    3: 'grid-cols-1 auto-rows-[300px] sm:grid-cols-2  lg:grid-cols-3',
    4: 'grid-cols-1 auto-rows-[278px] sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4'
}

const currentCols = ref(savedCols in gridClassesMap ? savedCols : 4)

// Вычисляем итоговый класс для контейнера
const currentGridClass = computed(() => gridClassesMap[currentCols.value])

// Функция для переключения по кругу
const toggleColumns = () => {
    const currentIndex = columnOptions.indexOf(currentCols.value)
    const nextIndex = (currentIndex + 1) % columnOptions.length
    const nextValue = columnOptions[nextIndex]

    currentCols.value = nextValue
    localStorage.setItem(STORAGE_KEY, String(nextValue))
}

// Ограничиваем массив для рендера в DOM
const visibleRecipes = computed(() => {
    return filteredRecipes.value.slice(0, visibleCount.value)
})

// Показывать кнопку «Показать все», если загружены не все отфильтрованные карточки
const hasMoreRecipes = computed(() => {
    return visibleCount.value < filteredRecipes.value.length
})

// Сбрасываем лимит при любом изменении фильтров или поиска
watch(filteredRecipes, () => {
    visibleCount.value = BATCH_SIZE
})

// Отрисовать сразу все отфильтрованные рецепты
function showAllRecipes() {
    visibleCount.value = filteredRecipes.value.length
}


// Показываем панель навигации, если страница достаточно длинная для прокрутки
// const showScrollNav = ref(false)
const scrollPercent = ref(0)

// Промежуточные точки навигации (в процентах от общей высоты)
const scrollStops = [
    { label: '25%', ratio: 0.25 },
    { label: '50%', ratio: 0.50 },
    { label: '75%', ratio: 0.75 }
]

// Плавная прокрутка на заданную долю высоты документа (от 0 до 1)
function scrollToRatio(ratio) {
    const maxScroll = document.documentElement.scrollHeight - window.innerHeight
    if (maxScroll <= 0) return

    window.scrollTo({
        top: Math.round(maxScroll * ratio),
        behavior: 'smooth'
    })
}





onMounted(() => {
    loadRecipes()

    observer = new IntersectionObserver(
        (entries) => {
            if (entries[0].isIntersecting && hasMoreRecipes.value) {
                visibleCount.value += BATCH_SIZE
            }
        },
        { rootMargin: '400px' }
    )

    if (sentinelRef.value) {
        observer.observe(sentinelRef.value)
    }

    // window.addEventListener('scroll', handleScroll, { passive: true })
})

onUnmounted(() => {
    if (observer) observer.disconnect()
    // window.removeEventListener('scroll', handleScroll)
})
</script>

<template>
    <div class="min-h-screen  bg-[#151e29] text-[#e2e8f0] font-sans antialiased no-print">
        <!-- Липкая шапка всегда в зоне видимости -->
        <div class="sticky -top-6 z-20 bg-[#151e29]/95 border-b border-[#2b394e]/60">
            <div class="max-w-7xl mx-auto px-4 sm:px-6 pt-4 ">
                <RecipesHeader
                    v-model:search="search"
                    v-model:selectedSections="selectedSections"
                    v-model:recipeFrom="recipeFrom"
                    v-model:recipeTo="recipeTo"
                    v-model:onlyFavorites="onlyFavorites"
                    :totalCount="recipes.length"
                    :foundCount="filteredRecipes.length"
                    :current-cols="currentCols"
                    :sections="sections"
                    @reset="resetFilters"
                    @columns="toggleColumns"
                />
            </div>
        </div>

        <div class="max-w-7xl mx-auto px-4 pt-40 sm:px-6 sm:pt-6 ">
            <div
                class="grid gap-4"
                :class="['grid gap-4', currentGridClass]"
            >
                <RecipeCard
                    v-for="recipe in visibleRecipes"
                    :key="recipe.id"
                    v-memo="[recipe.id, recipe.is_favorite, recipe.is_checked]"
                    :recipe="recipe"
                    class="recipe-card-optimized"
                    @select="openRecipe(recipe)"
                    @toggle-favorite="toggleFavorite(recipe)"
                />
            </div>

            <!-- Невидимый маячок для подгрузки следующей порции -->
            <div
                ref="sentinelRef"
                class="h-4 w-full"
            ></div>
        </div>

        <!-- Вертикальный столбик шорткатов навигации -->
        <div
            class="fixed bottom-18 right-5 z-30 flex flex-col items-center gap-1 p-1.5 rounded-2xl bg-[#1c2636]/95 backdrop-blur-sm border border-[#364761] shadow-xl">
            <!-- В самое начало -->
            <button
                type="button"
                @click="scrollToRatio(0)"
                title="В начало страницы"
                class="w-8 h-8 rounded-xl flex items-center justify-center text-[#e2e8f0] hover:bg-[#222e42] hover:text-[#13b890] transition-colors cursor-pointer"
            >
                <i class="pi pi-angle-double-up text-xs"></i>
            </button>

            <!-- Промежуточные точки (25%, 50%, 75%) -->
            <button
                v-for="stop in scrollStops"
                :key="stop.label"
                type="button"
                @click="scrollToRatio(stop.ratio)"
                :title="`Перейти к ${stop.label}`"
                class="w-8 h-7 rounded-lg text-[10px] font-bold transition-colors cursor-pointer flex items-center justify-center"
                :class="Math.abs(scrollPercent - stop.ratio * 100) < 12
                    ? 'bg-[#10a37f]/20 text-[#13b890] border border-[#10a37f]/40'
                    : 'text-[#94a3b8] hover:bg-[#222e42] hover:text-[#e2e8f0]'"
            >
                {{ stop.label }}
            </button>

            <!-- В самый конец -->
            <button
                type="button"
                @click="scrollToRatio(1)"
                title="В конец загруженного списка"
                class="w-8 h-8 rounded-xl flex items-center justify-center text-[#e2e8f0] hover:bg-[#222e42] hover:text-[#13b890] transition-colors cursor-pointer"
            >
                <i class="pi pi-angle-double-down text-xs"></i>
            </button>
        </div>

        <!-- Кнопка «Показать все» остается в правом нижнем углу -->
        <div
            v-if="hasMoreRecipes"
            class="fixed bottom-5 right-5 z-30"
        >
            <button
                type="button"
                @click="showAllRecipes"
                title="Отрисовать все найденные карточки сразу"
                class="h-10 px-4 rounded-full bg-[#1c2636] hover:bg-[#10a37f] text-[#13b890] hover:text-white border border-[#10a37f]/50 hover:border-[#10a37f] text-xs font-semibold flex items-center gap-1.5 shadow-lg cursor-pointer transition-colors"
            >
                <i class="pi pi-list text-xs"></i>
                <span>Показать все ({{ filteredRecipes.length }})</span>
            </button>
        </div>

    </div>

    <RecipeDetailModal
        v-for="(item, index) in recipeStack"
        :key="`${item.id}-${index}`"
        :recipe="item"
        :close-on-escape="index === recipeStack.length - 1"
        @update:recipe="val => handleUpdateStackRecipe(index, val)"
        @open-recipe="handleOpenLinkedRecipe"
    />
</template>

<style scoped>
.recipe-card-optimized {
    content-visibility: auto;
    contain-intrinsic-size: 220px;
}
</style>
