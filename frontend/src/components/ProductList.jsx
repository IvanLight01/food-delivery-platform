import { useState, useEffect } from 'react'
import ProductCard from './ProductCard'
import { getCategories } from '../services/api'

// Порядок отображения категорий в меню
const CATEGORY_ORDER = [
  'Салаты',
  'Закуски и гастробоксы',
  'Супы',
  'Вторые блюда',
  'Гарниры',
  'Пироги и выпечка',
  'Десерты',
  'Напитки',
  'Заготовки/замороженные продукты',
]

// Определяем позицию категории
function getCategoryPosition(name) {
  const index = CATEGORY_ORDER.indexOf(name)

  // Новые категории размещаем в конце списка
  // indexOf() возвращает -1, когда элемент не найден в массиве
  return index === -1 ? CATEGORY_ORDER.length : index
}
function ProductList({ products, onAddToCart }) {
  // Список категорий из backend
  const [categories, setCategories] = useState([])
  // null означает, что выбраны все блюда
  const [selectedCategory, setSelectedCategory] = useState(null)
  // Ошибка загрузки категорий
  const [categoryError, setCategoryError] = useState('')

  // Загружаем категории при открытии каталога
  useEffect(() => {
    async function loadCategories() {
      try {
        const data = await getCategories()
        // Отбираем активные категории и сортируем их
        setCategories(
          data
            .filter((category) => category.is_active)
            .sort((a, b) => getCategoryPosition(a.name) - getCategoryPosition(b.name)),
        )
      } catch (error) {
        setCategoryError(error.message)
      }
    }

    loadCategories()
  }, [])

  // Определяем порядок категорий по их ID
  const categoryPositions = new Map(categories.map((category, index) => [category.id, index]))

  // Сортируем копию массива блюд
  const sortedProducts = [...products].sort((a, b) => {
    const positionA = categoryPositions.get(a.category) ?? Infinity
    const positionB = categoryPositions.get(b.category) ?? Infinity

    // Сначала сортируем по категориям
    if (positionA !== positionB) {
      return positionA - positionB
    }

    // Внутри категории сортируем по алфавиту
    return a.name.localeCompare(b.name, 'ru')
  })
  // Фильтруем уже отсортированные блюда
  const filteredProducts =
    selectedCategory === null
      ? sortedProducts
      : sortedProducts.filter((product) => product.category === selectedCategory)

  return (
    <>
      {/* Переключатели категорий */}
      <nav className="category-filters" aria-label="Категории блюд">
        {/* Кнопка отображения всех блюд */}
        <button
          type="button"
          className={selectedCategory === null ? 'category-button active' : 'category-button'}
          aria-pressed={selectedCategory === null}
          onClick={() => setSelectedCategory(null)}
        >
          Все блюда
        </button>

        {/* Создаём кнопки из данных backend */}
        {categories.map((category) => (
          <button
            key={category.id}
            type="button"
            className={
              selectedCategory === category.id ? 'category-button active' : 'category-button'
            }
            aria-pressed={selectedCategory === category.id}
            onClick={() => setSelectedCategory(category.id)}
          >
            {category.name}
          </button>
        ))}
      </nav>

      {/* Ошибка загрузки категорий */}
      {categoryError && <p role="alert">{categoryError}</p>}

      {/* Отображаем блюда выбранной категории */}
      <div className="products">
        {filteredProducts.map((product) => (
          <ProductCard key={product.id} product={product} onAddToCart={onAddToCart} />
        ))}
      </div>

      {/* Если в категории пока нет блюд */}
      {filteredProducts.length === 0 && (
        <p className="category-empty">В этой категории пока нет блюд</p>
      )}
    </>
  )
}

export default ProductList
