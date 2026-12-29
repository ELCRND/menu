import { ref, computed } from "vue";

export function useRecipes() {
  const recipes = ref([]);
  const search = ref("");
  const selectedSections = ref([]);
  const recipeFrom = ref(null);
  const recipeTo = ref(null);
  const onlyFavorites = ref(false);
  const activeRecipe = ref(null);
  const linkedRecipe = ref(null);

  async function loadRecipes() {
    const res = await fetch("/api/recipes/");
    // const res = await fetch("/api/recipes");
    if (!res.ok) throw new Error("Не удалось загрузить сборник ТТК");
    recipes.value = await res.json();
  }

  const sections = computed(() => {
    const set = new Set(recipes.value.map((r) => r.section).filter(Boolean));
    return Array.from(set).sort();
  });

  const filteredRecipes = computed(() => {
    const q = search.value.toLowerCase().replace("ё", "е").trim();

    return recipes.value.filter((r) => {
      // 1. Фильтр по избранному
      if (onlyFavorites.value && !r.is_favorite) return false;

      // 2. Множественный фильтр по разделам (массив)
      if (
        selectedSections.value.length > 0 &&
        !selectedSections.value.includes(r.section)
      ) {
        return false;
      }

      // 3. Фильтр-диапазон по полю base_recipe_number
      const hasRange = recipeFrom.value !== null || recipeTo.value !== null;
      if (hasRange) {
        const num = Number(r.base_recipe_number);
        // Если у карточки нет номера или он не является числом — исключаем
        if (!r.base_recipe_number || Number.isNaN(num)) return false;
        if (recipeFrom.value !== null && num < recipeFrom.value) return false;
        if (recipeTo.value !== null && num > recipeTo.value) return false;
      }

      // 4. Текстовый поиск
      if (!q) return true;

      // Поиск по коду ТТК ("158.1") или базовому номеру ("158")
      const ttkCode = String(r.ttk_code || "").toLowerCase();
      const baseNum = String(r.base_recipe_number || "");
      const inNum =
        ttkCode === q || ttkCode.startsWith(`${q}.`) || baseNum === q;

      // Поиск по названию блюда (с нормализацией ё -> е)
      const inTitle = (r.title || "")
        .toLowerCase()
        .replace("ё", "е")
        .includes(q);

      // Поиск по составу (включая все альтернативные варианты в слоте)
      const inIng = r.variants?.some((v) =>
        v.ingredients?.some((slot) => {
          const matchMain = (slot.name || "")
            .toLowerCase()
            .replace("ё", "е")
            .includes(q);

          const matchOption = slot.options?.some((opt) =>
            (opt.name || "").toLowerCase().replace("ё", "е").includes(q),
          );

          return matchMain || matchOption;
        }),
      );

      return inNum || inTitle || inIng;
    });
  });

  function resetFilters() {
    search.value = "";
    selectedSections.value = [];
    onlyFavorites.value = false;
    recipeFrom.value = null;
    recipeTo.value = null;
  }

  async function toggleFavorite(recipe) {
    const res = await fetch(`/api/recipes/favorites/${recipe.id}`, {
      method: "POST",
    });
    if (!res.ok) return;
    const data = await res.json();
    recipe.is_favorite = data.is_favorite;
  }

  return {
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
    toggleFavorite,
  };
}
