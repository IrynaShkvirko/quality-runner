export const Order = z.object({ id: z.uuid() });
export const Line = z.strictObject({ extra: z.any() });
export const Raw = z.looseObject({});
