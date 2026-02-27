interface ValidationResult {
  valid: boolean;
  message?: string;
  normalized: string;
}

// Basic validation compatible with common A-share/H-share/US stock code formats
export const validateStockCode = (value: string): ValidationResult => {
  const normalized = value.trim().toUpperCase();

  if (!normalized) {
    return { valid: false, message: 'Please enter a stock code', normalized };
  }

  const patterns = [
    /^\d{6}$/, // A-share 6-digit number
    /^(SH|SZ)\d{6}$/, // A-share with exchange prefix
    /^\d{5}$/, // H-share (Hong Kong) 5-digit number
    /^[A-Z]{1,6}(\.[A-Z]{1,2})?$/, // Common US stock ticker
  ];

  const valid = patterns.some((regex) => regex.test(normalized));

  return {
    valid,
    message: valid ? undefined : 'Invalid stock code format',
    normalized,
  };
};
