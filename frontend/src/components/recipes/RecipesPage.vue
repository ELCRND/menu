<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRecipes } from '@/composables/useRecipes'

import RecipesHeader from './RecipesHeader.vue'
import RecipeCard from './RecipeCard.vue'
import RecipeDetailModal from './modals/RecipeDetailModal.vue'

const {
    recipes,
    search,
    selectedSection,
    onlyFavorites,
    activeRecipe,
    sections,
    filteredRecipes,
    loadRecipes,
    resetFilters,
    toggleFavorite
} = useRecipes()

// Количество карточек, отрисованных за один раз
const BATCH_SIZE = 36
const visibleCount = ref(BATCH_SIZE)
const sentinelRef = ref(null)
const showScrollTop = ref(false)
let observer = null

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

// Плавная прокрутка к началу страницы
function scrollToTop() {
    window.scrollTo({ top: 0, behavior: 'smooth' })
}

// Отслеживание прокрутки для кнопки «Наверх»
function handleScroll() {
    showScrollTop.value = window.scrollY > 400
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

    window.addEventListener('scroll', handleScroll, { passive: true })
})

onUnmounted(() => {
    if (observer) observer.disconnect()
    window.removeEventListener('scroll', handleScroll)
})
</script>

<template>
    <div class="min-h-screen bg-[#151e29] text-[#e2e8f0] font-sans antialiased no-print">
        <!-- Липкая шапка всегда в зоне видимости -->
        <div class="sticky -top-6 z-20 bg-[#151e29]/95 border-b border-[#2b394e]/60">
            <div class="max-w-7xl mx-auto px-4 sm:px-6 pt-4 ">
                <RecipesHeader
                    v-model:search="search"
                    v-model:section="selectedSection"
                    v-model:onlyFavorites="onlyFavorites"
                    :totalCount="recipes.length"
                    :foundCount="filteredRecipes.length"
                    :sections="sections"
                    @reset="resetFilters"
                />
            </div>
        </div>

        <div class="max-w-7xl mx-auto p-4 sm:p-6">
            <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
                <RecipeCard
                    v-for="recipe in visibleRecipes"
                    :key="recipe.id"
                    v-memo="[recipe.id, recipe.is_favorite, recipe.is_checked]"
                    :recipe="recipe"
                    class="recipe-card-optimized"
                    @select="activeRecipe = recipe"
                    @toggle-favorite="toggleFavorite(recipe)"
                />
            </div>

            <!-- Невидимый маячок для подгрузки следующей порции -->
            <div
                ref="sentinelRef"
                class="h-4 w-full"
            ></div>
        </div>

        <!-- Плавающие кнопки управления в левом нижнем углу -->
        <div
            v-if="showScrollTop || hasMoreRecipes"
            class="fixed bottom-5 right-5 z-30 flex items-center gap-2"
        >
            <!-- Кнопка «Наверх» -->
            <button
                v-if="showScrollTop"
                type="button"
                @click="scrollToTop"
                title="Вернуться наверх"
                class="h-10 px-3.5 rounded-full bg-[#1c2636] hover:bg-[#222e42] text-[#e2e8f0] hover:text-[#13b890] border border-[#364761] hover:border-[#10a37f] text-xs font-semibold flex items-center gap-1.5 shadow-lg cursor-pointer transition-colors"
            >
                <i class="pi pi-arrow-up text-xs"></i>
                <span>Наверх</span>
            </button>

            <!-- Кнопка «Показать все» со счетчиком -->
            <button
                v-if="hasMoreRecipes"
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

    <RecipeDetailModal v-model:recipe="activeRecipe" />
</template>

<style scoped>
.recipe-card-optimized {
    content-visibility: auto;
    contain-intrinsic-size: 220px;
}
</style>
