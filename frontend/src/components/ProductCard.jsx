// Компонент отображает одно блюдо
function ProductCard({ product, onAddToCart }) {
  return (
    <div className="product-card">
      {/* Фотография набора */}
      <div className="product-image">
        {product.image ? (
          <img src={product.image} alt={product.name} loading="lazy" />
        ) : (
          <div className="product-image-placeholder">🍽️</div>
        )}
      </div>{' '}
      {/* Название блюда */}
      <h3>{product.name}</h3>
      {/* Характеристики семейного набора */}
      <div className="product-details">
        {/* Вес или объём одного набора */}
        {product.weight != null && (
          <span>
            ⚖️ {product.weight} {product.unit}
          </span>
        )}

        {/* Примерное количество порций */}
        {product.servings != null && <span>🍽️ ≈ {product.servings} порции</span>}
      </div>
      {/* Краткое описание блюда */}
      <p className="product-description">{product.description}</p>
      {/* Цена */}
      <p>
        <strong>Цена: {product.price} ₽</strong>
      </p>
      {/* Кнопка добавления в корзину */}
      <button onClick={() => onAddToCart(product)}>В корзину</button>
    </div>
  )
}

// Позволяет импортировать компонент в другие файлы
export default ProductCard
