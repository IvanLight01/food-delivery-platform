// Компонент одного блюда внутри корзины
function CartItem({ item, onIncrease, onDecrease }) {
  return (
    <div className="cart-item">
      {/* Название блюда */}
      <h3>{item.name}</h3>

      {/* Цена одной порции */}
      <p>Цена: {item.price} ₽</p>

      {/* Управление количеством */}
      <div className="cart-quantity">
        <button onClick={() => onDecrease(item.id)}>−</button>
        <span>{item.quantityInCart}</span>
        <button onClick={() => onIncrease(item)}>+</button>
        {/* Стоимость всех выбранных наборов блюда */}
        <strong className="cart-item-subtotal">
          {(Number(item.price) * item.quantityInCart).toFixed(2)} ₽
        </strong>{' '}
      </div>
    </div>
  )
}

export default CartItem
