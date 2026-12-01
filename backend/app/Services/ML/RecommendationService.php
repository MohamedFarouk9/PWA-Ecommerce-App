<?php

declare(strict_types=1);

namespace App\Services\ML;

use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use Throwable;

class RecommendationService
{
    private string $baseUrl;
    private float $timeout;
    private int $cacheTtl;
    private bool $enabled;

    public function __construct()
    {
        $this->baseUrl = rtrim((string) config('services.ml_service.url', 'http://127.0.0.1:8001'), '/');
        $this->timeout = (float) config('services.ml_service.timeout', 1.5);
        $this->cacheTtl = (int) config('services.ml_service.cache_ttl', 900);
        $this->enabled = (bool) config('services.ml_service.enabled', true);
    }

    /**
     * Fetch ranked ML recommendations for a product.
     * Returns null when the ML service is disabled, offline, or times out so
     * callers can seamlessly fall back to SQL without degrading latency.
     *
     * @return array<int, array<string, mixed>>|null
     */
    public function getRecommendations(int $productId, int $limit = 6): ?array
    {
        if (!$this->enabled) {
            return null;
        }

        $cacheKey = "ml:recs:product:{$productId}:limit:{$limit}";
        $cached = Cache::get($cacheKey);
        if (is_array($cached) && !empty($cached)) {
            return $cached;
        }

        try {
            $response = Http::timeout($this->timeout)
                ->acceptJson()
                ->get("{$this->baseUrl}/recommend/{$productId}", [
                    'limit' => $limit,
                ]);

            if (!$response->successful()) {
                return null;
            }

            $recs = $response->json('recommendations');
            if (!is_array($recs) || empty($recs)) {
                return null;
            }

            // Cache only valid non-empty ML responses (never cache transient outages)
            Cache::put($cacheKey, $recs, $this->cacheTtl);

            return $recs;
        } catch (Throwable $e) {
            Log::warning('ML RecommendationService unavailable, falling back to SQL.', [
                'product_id' => $productId,
                'error' => $e->getMessage(),
            ]);

            return null;
        }
    }

    /**
     * Health check for the Admin ML Inspector.
     *
     * @return array<string, mixed>
     */
    public function health(): array
    {
        try {
            $response = Http::timeout($this->timeout)
                ->acceptJson()
                ->get("{$this->baseUrl}/health");

            if ($response->successful()) {
                return array_merge(['online' => true], (array) $response->json());
            }
        } catch (Throwable $e) {
            return [
                'online' => false,
                'status' => 'offline',
                'error' => $e->getMessage(),
            ];
        }

        return [
            'online' => false,
            'status' => 'unreachable',
        ];
    }

    /**
     * Trigger on-demand model retraining on the FastAPI microservice.
     *
     * @return array<string, mixed>
     */
    public function retrain(): array
    {
        $response = Http::timeout(60)
            ->acceptJson()
            ->post("{$this->baseUrl}/retrain");

        if (!$response->successful()) {
            return [
                'ok' => false,
                'error' => $response->json('detail') ?? 'Retrain request failed',
            ];
        }

        return array_merge(['ok' => true], (array) $response->json());
    }
}
