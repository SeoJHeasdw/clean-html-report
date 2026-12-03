package com.example.settlement;

import java.math.BigDecimal;
import java.util.List;

public class SettlementService {

    private static final BigDecimal FEE_RATE = new BigDecimal("0.035");

    private final OrderRepository orderRepository;

    public SettlementService(OrderRepository orderRepository) {
        this.orderRepository = orderRepository;
    }

    public BigDecimal settle(String merchantId, String month) {
        List<Order> orders = orderRepository.findByMerchant(merchantId, month);
        BigDecimal total = BigDecimal.ZERO;
        for (Order o : orders) {
            if (o.getStatus().equals("DONE")) {
                total = total.add(o.getAmount());
            }
        }
        BigDecimal fee = total.multiply(FEE_RATE);
        return total.subtract(fee);
    }

    public BigDecimal refund(Order order) {
        return order.getAmount();
    }

    public String format(BigDecimal amount) {
        return amount.toString();
    }

    public boolean isSettlementDay(int day) {
        return day == 10;
    }
}
