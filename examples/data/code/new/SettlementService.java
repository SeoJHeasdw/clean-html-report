package com.example.settlement;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.List;

public class SettlementService {

    private static final BigDecimal FEE_RATE = new BigDecimal("0.032");

    private final OrderRepository orderRepository;
    private final FeePolicy feePolicy;

    public SettlementService(OrderRepository orderRepository, FeePolicy feePolicy) {
        this.orderRepository = orderRepository;
        this.feePolicy = feePolicy;
    }

    public BigDecimal settle(String merchantId, String month) {
        List<Order> orders = orderRepository.findByMerchant(merchantId, month);
        BigDecimal total = orders.stream()
                .filter(o -> OrderStatus.DONE == o.getStatus())
                .map(Order::getAmount)
                .reduce(BigDecimal.ZERO, BigDecimal::add);
        BigDecimal fee = feePolicy.rateFor(merchantId, FEE_RATE).multiply(total)
                .setScale(0, RoundingMode.HALF_UP);
        return total.subtract(fee);
    }

    public BigDecimal refund(Order order) {
        if (order.getRefundedAmount() != null) {
            return order.getAmount().subtract(order.getRefundedAmount());
        }
        return order.getAmount();
    }

    public String format(BigDecimal amount) {
        return String.format("%,d", amount.longValue());
    }

    public boolean isSettlementDay(int day) {
        return day == 10;
    }
}
