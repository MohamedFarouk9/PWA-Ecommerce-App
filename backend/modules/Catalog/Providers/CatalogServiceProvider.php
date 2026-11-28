<?php

declare(strict_types=1);

namespace Modules\Catalog\Providers;

use Illuminate\Support\Facades\Route;
use Illuminate\Support\ServiceProvider;
use Modules\Catalog\Repositories\Contracts\CategoryRepositoryInterface;
use Modules\Catalog\Repositories\Contracts\ProductDetailsRepositoryInterface;
use Modules\Catalog\Repositories\Contracts\SectionRepositoryInterface;
use Modules\Catalog\Repositories\Contracts\SliderRepositoryInterface;
use Modules\Catalog\Repositories\Eloquent\CategoryRepository;
use Modules\Catalog\Repositories\Eloquent\ProductDetailsRepository;
use Modules\Catalog\Repositories\Eloquent\SectionRepository;
use Modules\Catalog\Repositories\Eloquent\SliderRepository;

final class CatalogServiceProvider extends ServiceProvider
{
    public function register(): void
    {
        $this->app->bind(CategoryRepositoryInterface::class, CategoryRepository::class);
        $this->app->bind(SectionRepositoryInterface::class, SectionRepository::class);
        $this->app->bind(SliderRepositoryInterface::class, SliderRepository::class);
        $this->app->bind(ProductDetailsRepositoryInterface::class, ProductDetailsRepository::class);
    }

    public function boot(): void
    {
        $this->registerRoutes();
        $this->registerMigrations();
    }

    protected function registerRoutes(): void
    {
        $webRoutes = __DIR__.'/../routes/web.php';
        if (file_exists($webRoutes)) {
            Route::middleware(['web', 'auth', 'admin'])
                ->prefix('admin')
                ->name('admin.')
                ->group($webRoutes);
        }
    }

    protected function registerMigrations(): void
    {
        $migrations = __DIR__.'/../Database/Migrations';
        if (is_dir($migrations)) {
            $this->loadMigrationsFrom($migrations);
        }
    }
}
